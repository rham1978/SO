"""

SIMULADOR CLÍNICA GINECOLÓGICA — VERSIÓN PARALELIZADA

Cambios respecto a la línea base:
  - main() usa ProcessPoolExecutor para correr réplicas en paralelo.
  - _run_worker() es un wrapper de nivel módulo (pickleable) que reconstruye
    SimConfig desde un dict antes de llamar run_once(), evitando problemas de
    pickle con dataclasses que tienen field(default_factory=...).
  - El número de workers se controla con CFG.n_workers (0 = auto = nCPUs).
  - El plot y los prints siguen corriendo en el proceso principal.
  - Todo lo demás es idéntico a la línea base.

"""

import simpy
import random
import numpy as np
import logging
import abc
from collections import deque, defaultdict
from dataclasses import dataclass, field
from enum import Enum
from typing import FrozenSet, Optional
import itertools
import statistics as stats

# ── Paralelismo ──────────────────────────────────────────────────────────────
import concurrent.futures
import multiprocessing
import dataclasses

# ========================
# Logging estructurado
# ========================
log = logging.getLogger("clinica")

# ========================
# Priority enum
# ========================
class Priority(str, Enum):
    HIGH = "high"
    MID  = "mid"
    LOW  = "low"

# ========================
# Feriados / cierres (AUDITORIA etapa 0, decision del autor)
# Solo: Semana Santa (viernes y sabado santo), Fiestas Patrias y fiestas de fin de ano.
# La semana 0 de la simulacion empieza el lunes SIM_START_DATE. Se puede desactivar con SIM_SIN_FERIADOS=1.
# ========================
import os as _os
import datetime as _dt

SIM_START_DATE = _dt.date(2026, 1, 5)   # lunes

def _pascua(y):
    a=y%19; b=y//100; c=y%100; d=b//4; e=b%4; f=(b+8)//25; g=(b-f+1)//3
    h=(19*a+b-d-g+15)%30; i=c//4; k=c%4; l=(32+2*e+2*i-h-k)%7; m=(a+11*h+22*l)//451
    mes=(h+l-7*m+114)//31; dia=((h+l-7*m+114)%31)+1
    return _dt.date(y,mes,dia)

def _feriados(start, weeks=52):
    fin = start + _dt.timedelta(days=weeks*7)
    out=set()
    for y in range(start.year, fin.year + 1):
        pas=_pascua(y)
        out |= {pas-_dt.timedelta(days=2), pas-_dt.timedelta(days=1)}      # Viernes y Sabado Santo
        out |= {_dt.date(y,9,18), _dt.date(y,9,19)}                        # Fiestas Patrias
        out |= {_dt.date(y,12,25), _dt.date(y,1,1)}                        # Navidad, Ano Nuevo
    return sorted(d for d in out if start <= d < fin)

FERIADOS_FECHAS = [] if _os.environ.get("SIM_SIN_FERIADOS") == "1" else _feriados(SIM_START_DATE)
CLOSED_DAYS = frozenset((d - SIM_START_DATE).days for d in FERIADOS_FECHAS)

# ========================
# Clase Calendar
# ========================
@dataclass(frozen=True)
class Calendar:
    start_hour: int
    end_hour:   int
    weekdays:   FrozenSet[int] = frozenset(range(5))
    closed_days: FrozenSet[int] = CLOSED_DAYS

    def is_work_minute(self, t: float) -> bool:
        day = int(t // (24 * 60))
        dow = day % 7
        if dow not in self.weekdays or day in self.closed_days:
            return False
        m = t % (24 * 60)
        return (self.start_hour * 60) <= m < (self.end_hour * 60)

    def next_work_minute(self, t: float) -> float:
        if self.is_work_minute(t):
            return t
        day = int(t // (24 * 60))
        while True:
            dow = day % 7
            if dow in self.weekdays and day not in self.closed_days:
                start = day * 24 * 60 + self.start_hour * 60
                if t <= start:
                    return float(start)
            day += 1
            t = day * 24 * 60

    def end_of_day(self, t: float) -> float:
        day = int(t // (24 * 60))
        return float(day * 24 * 60 + self.end_hour * 60)

    def total_work_minutes_until(self, horizon_min: float) -> float:
        total = 0.0
        day_idx = 0
        while True:
            day_start = day_idx * 24 * 60
            if day_start >= horizon_min:
                break
            dow = day_idx % 7
            if dow in self.weekdays and day_idx not in self.closed_days:
                start = day_start + self.start_hour * 60
                end   = day_start + self.end_hour   * 60
                if start < horizon_min:
                    total += max(0.0, min(end, horizon_min) - start)
            day_idx += 1
        return total

    def consume(self, env, minutes: float):
        remaining = float(minutes)
        while remaining > 1e-9:
            t1 = self.next_work_minute(env.now)
            if t1 > env.now:
                yield env.timeout(t1 - env.now)
            end_today = self.end_of_day(env.now)
            dt = min(remaining, end_today - env.now)
            if dt <= 0:
                yield env.timeout(self.next_work_minute(env.now + 1) - env.now)
                continue
            yield env.timeout(dt)
            remaining -= dt

    def add_workdays(self, t0: float, workdays: int) -> float:
        t = t0
        if not self.is_work_minute(t):
            t = self.next_work_minute(t)
        days = 0
        while days < workdays:
            end_today = self.end_of_day(t)
            t = self.next_work_minute(end_today + 1)
            days += 1
        return t

    def workdays_before(self, t0: float, workdays: int) -> float:
        t = t0
        if not self.is_work_minute(t):
            t = self.next_work_minute(t)
        days = 0
        while days < workdays:
            day = int(t // (24 * 60))
            start_today = day * 24 * 60 + self.start_hour * 60
            if t > start_today:
                t = start_today
            else:
                day -= 1
                while (day % 7) not in self.weekdays or day in self.closed_days:
                    day -= 1
                t = day * 24 * 60 + self.end_hour * 60
                days += 1
        return t


CAL_UGD     = Calendar(start_hour=8,  end_hour=16)
CAL_MATRONA = Calendar(start_hour=8,  end_hour=15)
CAL_LUNES   = Calendar(start_hour=8,  end_hour=16, weekdays=frozenset({0}))

# ========================
# Config dataclass
# ========================
@dataclass
class SimConfig:
    # Horizonte
    weeks_to_simulate:  int   = 52
    replications:       int   = 10
    random_seed_base:   int   = 202

    # Modo benchmark: desactiva patient_trace y series de tiempo detalladas.
    # Reduce ~30% el tiempo de ejecución. Activar en benchmark_riguroso.
    benchmark_mode: bool = False

    # ── NUEVO: control de paralelismo ─────────────────────────────────────────
    # 0 = automático (usa todos los CPUs disponibles)
    # N > 0 = usa exactamente N procesos
    n_workers: int = 0

    matrona_capacity: int = 1

    # Agenda semanal
    publish_lead_workdays: int = 5

    fixed_weekly_capacity:  int   =  16
    use_fixed_weekly_capacity: bool = False

    blocked_pct:    float = 0.32
    cnu_pct:        float = 0.07   # CNU 7 % del diagrama del servicio (restaurado: con los cupos de las agendas reproduce los 11.4 atendidos/sem)

    # AUDITORIA etapa 1: el Excel de lista de espera ya excluye el rechazo APS (decision del autor) -> 0.0
    aps_reject_p: float = 0.0

    lead_short_hours: float = 48.0

    # Backlog inicial 1ra consulta
    backlog_low_n:  int = 2
    backlog_mid_n:  int = 147
    backlog_high_n: int = 267   # 2+147+267 = 416 pacientes al 30-sep (datos del usuario)

    # Backlog POST inicial
    seed_post_backlog_at_t0:    bool  = True
    post_init_preq_n:           int   = 200
    post_init_control_n:        int   = 700
    post_init_surgery_waitlist_n: int = 170
    post_init_priority_share: dict = field(default_factory=lambda: {
        "high": 0.72, "mid": 0.26, "low": 0.02
    })
    post_backlog_beta_kappa: float = 10.0

    # Horario laboral
    work_start_h: int = 8
    work_end_h:   int = 16

    # Llegadas
    nb_arrivals_n: float = 8.99
    nb_arrivals_p: float = 0.7157

    # Reconversión
    reconv_capacity:           int   = 3
    reconv_duration_min:       float = 5.0
    reconv_sla_max_wait_workd: int   = 5

    # Agente
    agent_capacity:          int   = 1
    # AUDITORIA etapa 5 (autor): el incumbente logra contactar al 70 % (no contactable 30 %); con mas dias de publicacion sube a 85 %
    not_contactable_p: float = 0.30
    agent_limit_to_weekdays: bool  = True
    contact_attempt_min:     float = 5.0
    # AUDITORIA etapa 5: otras llamadas del agente hasta completar ~100 por semana (diagrama del servicio)
    extra_agent_calls_per_week: float = 32.0
    max_contact_attempts:    int   = 3
    case_time_long_min:      float = 5.0
    case_time_short_min:     float = 15.0
    weekly_cap_long:         int   = 20
    weekly_cap_short:        int   = 20
    confirm_ok_p:            float = 0.75
    confirm_decision_cancel_p: float = 0.22
    min_lead_publish_hours:  float = 0.0

    # 1ra consulta
    consult_duration_min:    float = 20.0
    # AUDITORIA etapa 6 (autor): la primera consulta dura 30 min (el control post sigue en consult_duration_min)
    first_consult_duration_min: float = 30.0
    # AUDITORIA etapa 6 (diagrama del servicio): cancela 'a la hora' una cita agendada con <48 h -> vuelve a la lista de espera
    short_cancel_p: float = 0.33
    gamma_shape:             float = 3.00   # tabla dinamica de agendas, jul-sep 2025 (regimen actual): cupos nueva media 19.9 sd 11.2 /sem; periodo completo seria 1.97/6.92; ene-jun 2.01/5.27
    gamma_scale:             float = 6.47   # media = 0.5 + 3.00*6.47 = 19.9
    day_share: dict = field(default_factory=lambda: {
        0: 0.09, 1: 0.41, 2: 0.19, 3: 0.15, 4: 0.16
    })
    unused_pct: float = 0.0

    # Post consulta
    endo_p:            float = 0.30
    endo_p_by_priority: bool = True
    endo_p_high:       float = 0.18
    endo_p_mid:        float = 0.12
    endo_p_low:        float = 0.08
    special_dx_share:  float = 0.20
    # AUDITORIA etapa 7 (autor): alta directa tras la primera consulta
    first_consult_discharge_p: float = 0.10
    special_dx_booking_min: float = 5.0

    # Matrona
    matrona_booking_min:     float = 5.0
    matrona_review_min_low:  float = 20.0
    matrona_review_min_high: float = 30.0
    matrona_first_review_min: float = 5.0

    # Control post
    use_fixed_post_control_hours : bool = False
    fixed_post_control_capacity:  int  = 40
    post_control_hours_base:      float = 3.5
    post_control_hours_mult:      float = 26.8
    post_control_beta_a:          float = 0.945
    post_control_beta_b:          float = 1.63
    day_share_post: dict = field(default_factory=lambda: {
        0: 0.09, 1: 0.43, 2: 0.18, 3: 0.15, 4: 0.15
    })

    blocked_pct_post_control: float = 0.34
    nsp_matrona_p:    float = 0.09

    # Rutas post
    control_share: float = 0.67
    preq_share:    float = 0.05

    control_assign_matrona_p:  float = 0.70
    control_labs_p:            float = 0.67
    empty_control_p_ugd:       float = 0.3
    max_control_rebooks:       int   = 3   # AUDITORIA etapa 9 (autor): 3 intentos; luego sale del sistema
    max_empty_control_repeats: int   = 2
    # AUDITORIA etapa 9 (autor): endometriosis: tras la consulta a los 30 dias, 2 consultas de seguimiento cada 6 meses
    endo_followup_repeats:     int   = 2
    first_pick_rule: str = 'prioridad_sesgo_nuevos'   # 'prioridad_antiguedad' | 'prioridad_azar' | 'prioridad_sesgo_nuevos' | 'observada_excel'
    post_pick_rule: str = 'prioridad_sesgo_nuevos'   # controles/post: 'prioridad_antiguedad' (original) | 'prioridad_sesgo_nuevos'
    first_pick_recent_p:       float = 0.20   # prob. de que el agendador tome al paciente mas reciente
    first_pick_high_weight:    float = 3.3    # peso de prioridad alta vs media en la eleccion al azar
    # AUDITORIA etapa 12: controles adicionales por paciente (escenarios de incertidumbre). 0.0 = un control y alta (actual);
    # n medio de controles = 1/(1-p): 0.5 -> 2; 0.75 -> 4
    control_extra_p:           float = 0.0
    # HCMS: peso lambda (dias de ATS por unidad de C) del objetivo J = ATS_penalizado + lambda*(C-1); se puede fijar con la variable de entorno HCMS_LAMBDA
    lambda_hcms:              float = 77.0   # = mu * ats_ref_hcms (mu=0.25)
    # Estandarizacion: J = ATS_pen + mu*ATS_REF*(C-1) (en dias) <=> J/ATS_REF = ATS_pen/ATS_REF + mu*(C-1). ATS_REF = ATS penalizado del incumbente (a fijar con 50 replicas).
    ats_ref_hcms:             float = 308.0   # ATS penalizado del incumbente (50 replicas, semillas 900000+): 308,0 (sd 7,4)
    mu_hcms:                  float = 0.25
    control_extra_gap_days:    float = 30.0
    control_extra_max:         int   = 8
    endo_followup_gap_days:    float = 182.0

    # Ecografías y labs
    ugd_us_per_week:    int   = 25
    ugd_us_extra_pct:   float = 0.00
    ugd_us_duration_min: float = 60.0
    ugd_lab_per_week:   int   = 54
    ugd_lab_duration_min: float = 60.0
    ugd_lab_lead_days:  int   = 2

    mat_us_per_week:    int   = 25
    mat_us_duration_min: float = 60.0
    # AUDITORIA etapa 8 (autor): la ecografia de matrona tiene un plazo minimo de 2 semanas (14 dias)
    mat_us_lead_days:   int   = 14
    # AUDITORIA etapa 8 (autor): los examenes se pueden agendar con antelacion, respetando prioridad y antiguedad.
    # True: cupos publicados con 'exam_publish_horizon_weeks' semanas de antelacion y cola por prioridad/antiguedad.
    # False: comportamiento original (solo la semana en curso, reintento cada 10 min).
    exam_advance_booking: bool = True
    exam_publish_horizon_weeks: int = 4
    mat_lab_per_week:   int   = 25
    mat_lab_duration_min: float = 60.0
    mat_lab_lead_days:  int   = 2

    # Prequirúrgico
    preq_select_per_week:     int   = 6
    preq_special_treat_p:     float = 0.10
    preq_special_treat_days:  int   = 7

    # Quirúrgico
    quir_altered_p:                    float = 0.50
    quir_altered_option_specialist_p:  float = 0.50
    anesth_visit_min:      float = 20.0
    anesth_lead_days_min:  int   = 21
    anesth_lead_days_max:  int   = 30
    quir_altered_treatment_days: int = 7

    # Cirugía
    surg_throughput_per_week: int = 20
    crs_lead_days_min: int = 60
    crs_lead_days_max: int = 90

    # Post-op
    becado_visit_min: float = 20.0
    becado_request_after_surgery_days_min: int = 4
    becado_request_after_surgery_days_max: int = 6
    becado_book_within_days: int = 5

    @property
    def sim_time_min(self) -> float:
        return self.weeks_to_simulate * 7 * 24 * 60

    @property
    def days_to_simulate(self) -> int:
        return self.weeks_to_simulate * 7


CFG = SimConfig()

# ========================
# Distribuciones
# ========================
POST_BACKLOG_WAIT_STATS = {
    "high": {"min": 7,  "max": 544, "mean": 125.9667832},
    "mid":  {"min": 7,  "max": 684, "mean": 113.9665072},
    "low":  {"min": 14, "max": 643, "mean": 132.7058824},
}

def draw_post_backlog_wait_days(rng, priority: str, kappa: float = 10.0) -> float:
    s = POST_BACKLOG_WAIT_STATS[priority]
    a, b, mu = float(s["min"]), float(s["max"]), float(s["mean"])
    if b <= a:
        return a
    m = (mu - a) / (b - a)
    m = min(max(m, 1e-6), 1 - 1e-6)
    alpha = max(1e-3, m * kappa)
    beta  = max(1e-3, (1.0 - m) * kappa)
    return a + (b - a) * rng.beta(alpha, beta)

# AUDITORIA etapa 2: dias ya esperados de la lista inicial, recalibrados con el Excel de lista de espera
# (CMI, consulta nueva, al 30-sep-2025: 253 alta, 139 media). Beta escalada sobre [0, escala]; dias = escala*Beta - 0.5.
def draw_backlog_days_high(rng) -> float:
    return max(0.0, 270.0 * rng.beta(1.000, 1.438) - 0.5)

def draw_backlog_days_mid(rng) -> float:
    return max(0.0, 245.0 * rng.beta(0.840, 1.138) - 0.5)

def draw_daily_arrival_count(rng, cfg) -> int:
    # AUDITORIA etapa 1: se permiten dias con cero llegadas (antes se re-sorteaba el cero)
    return int(rng.negative_binomial(cfg.nb_arrivals_n, cfg.nb_arrivals_p))

def local_adjust_minutes_by_priority(rng, priority: str, cfg) -> float:
    workday_minutes = (cfg.work_end_h - cfg.work_start_h) * 60
    if priority == Priority.HIGH:
        return float(rng.uniform(0.5 * workday_minutes, 2.0 * workday_minutes))
    elif priority == Priority.MID:
        return float(rng.uniform(1.0 * workday_minutes, 4.0 * workday_minutes))
    else:
        return float(rng.uniform(1.0 * workday_minutes, 5.0 * workday_minutes))

# ========================
# Utilidades calendario
# ========================
def is_work_minute(t): return CAL_UGD.is_work_minute(t)
def next_work_minute(t): return CAL_UGD.next_work_minute(t)
def consume_work_minutes(env, minutes): yield from CAL_UGD.consume(env, minutes)
def total_work_minutes_until(h): return CAL_UGD.total_work_minutes_until(h)
def add_workdays(t0, wd): return CAL_UGD.add_workdays(t0, wd)
def workdays_before(t0, wd): return CAL_UGD.workdays_before(t0, wd)

def is_matrona_work_minute(t): return CAL_MATRONA.is_work_minute(t)
def next_matrona_work_minute(t): return CAL_MATRONA.next_work_minute(t)
def total_matrona_work_minutes_until(h): return CAL_MATRONA.total_work_minutes_until(h)

def next_agent_minute(t, agent_days, cfg):
    cal = Calendar(start_hour=cfg.work_start_h, end_hour=cfg.work_end_h,
                   weekdays=frozenset(agent_days))
    return cal.next_work_minute(t)

def total_agent_minutes_until(h, agent_days, cfg):
    cal = Calendar(start_hour=cfg.work_start_h, end_hour=cfg.work_end_h,
                   weekdays=frozenset(agent_days))
    return cal.total_work_minutes_until(h)

def week_index_from_time(t): return int(t // (7 * 24 * 60))

# AUDITORIA etapa 5 (decision del autor): el agente trabaja de lunes a viernes, tanto en 1ra consulta como en post-consulta
AGENT_BOOKING_WEEKDAYS_FIRST = {0,1,2,3,4}
AGENT_BOOKING_WEEKDAYS_POST  = {0,1,2,3,4}

# ========================
# Estructuras
# ========================
@dataclass(frozen=True)
class Patient:
    pid: int
    priority: str
    days_wait_at_start: float
    enqueued_at: float
    is_backlog: bool
    endometriosis: bool

@dataclass
class Booking:
    patient: Patient
    booked_at: float
    slot_time: float
    lead_hours: float
    result: Optional[str] = None

@dataclass
class PostNeed:
    nid: int
    patient: Patient
    not_before: float
    source: str
    kind: str
    requires_labs: bool
    requires_us: bool
    empty_repeat_left: int
    rebooks_left: int
    queue_priority: str
    done_event: simpy.Event

# ========================
# KPIs
# ========================
class KPIs:
    def __init__(self):
        self.bookings = 0
        self.bookings_by_pri = {p: 0 for p in Priority}
        self.attended = 0
        self.attended_by_pri = {p: 0 for p in Priority}
        self.not_contactable = 0
        self.unreachable_removed = 0
        self.canceled = 0
        self.cnu_count = 0

        self.total_time_all = []
        self.total_time_all_by_pri = {p: [] for p in Priority}
        self.first_closed_total_time_all = []
        self.first_closed_total_time_all_by_pri = {p: [] for p in Priority}
        self.first_closed_backlog_time_all = []
        self.first_closed_process_time_all = []
        self.first_attended_total_time_all = []
        self.first_attended_total_time_all_by_pri = {p: [] for p in Priority}
        self.first_attended_backlog_time_all = []
        self.first_attended_process_time_all = []
        self.pre_system_wait_by_pri = {p: [] for p in Priority}
        self.local_adjust_by_pri    = {p: [] for p in Priority}
        self.agendamiento_by_pri    = {p: [] for p in Priority}
        self.wait_before_care_by_pri= {p: [] for p in Priority}

        self.agent_time_total = 0.0
        self.slot_minutes_published  = 0.0
        self.specialist_minutes_used = 0.0

        self.ts_time_min = []
        self.ts_cum_wait_total = []
        self.ts_cum_att_total  = []
        self.ts_diff_total     = []

        self.post_entered = 0
        self.post_completed = 0
        self.post_entered_by_pri  = {p: 0 for p in Priority}
        self.post_completed_by_pri= {p: 0 for p in Priority}
        self.post_route_counts = {"control": 0, "preq": 0, "quir": 0, "alta": 0}
        self.post_control_bookings = 0
        self.post_control_attended = 0
        self.post_control_blocked  = 0
        self.post_control_nsp      = 0
        self.post_control_empty    = 0
        self.post_control_bookings_by_source = {"matrona": 0, "ugd": 0}
        self.post_control_att_by_source      = {"matrona": 0, "ugd": 0}
        self.post_control_minutes_published  = 0.0
        self.post_control_minutes_used       = 0.0
        self.post_agent_time_total   = 0.0
        self.post_matrona_time_total = 0.0
        self.post_anesth_attended = 0
        self.post_becado_attended = 0

        self.post_total_time_all  = []
        self.total_time_full_all  = []

        self.ts_post_time_min = []
        self.ts_post_entered_cum  = []
        self.ts_post_completed_cum= []
        self.ts_post_in_process   = []
        self.ts_post_control_attended_cum = []

        self.waitq_minutes   = defaultdict(list)
        self.waitslot_minutes= defaultdict(list)

        self.ts_week_idx  = []
        self.ts_wl_first  = []
        self.ts_wl_control= []
        self.ts_wl_preq   = []
        self.ts_wl_quir   = []

        self.ts_month_idx   = []
        self.ts_m_wl_first  = []
        self.ts_m_wl_control= []
        self.ts_m_wl_preq   = []
        self.ts_m_wl_quir   = []

        self.quir_altered_total     = 0
        self.quir_altered_treatment = 0
        self.quir_altered_specialist= 0
        self.quir_altered_anesth    = 0

    def add_waitq(self, key, minutes):
        if minutes is not None:
            self.waitq_minutes[key].append(float(minutes))

    def add_waitslot(self, key, minutes):
        if minutes is not None:
            self.waitslot_minutes[key].append(float(minutes))


# ========================
# Modelo base (ABC)
# ========================
class ClinicModelBase(abc.ABC):
    @abc.abstractmethod
    def arrival_at(self, t_arr): ...
    @abc.abstractmethod
    def reconversion_pipeline(self, patient): ...
    @abc.abstractmethod
    def start_post_consulta(self, patient, t_first_end): ...
    @abc.abstractmethod
    def route_control(self, patient): ...
    @abc.abstractmethod
    def route_preq(self, patient): ...
    @abc.abstractmethod
    def route_quir(self, patient, from_preq): ...
    @abc.abstractmethod
    def route_surgery_waitlist(self, patient): ...
    @abc.abstractmethod
    def agent_dispatcher_first(self): ...
    @abc.abstractmethod
    def agent_dispatcher_post_ugd(self): ...
    @abc.abstractmethod
    def dispatcher_post_matrona(self): ...


# ========================
# Modelo concreto
# ========================
class ClinicModelAdjusted(ClinicModelBase):

    def __init__(self, env, rng, cfg: SimConfig = None):
        self.env = env
        self.rng = rng
        self.cfg = cfg or CFG
        self.kpis = KPIs()
        self._id_seq       = itertools.count(1)
        self._post_need_id = itertools.count(1)

        self.patient_state   = {}
        self.active_non_surgery = set()
        self.daily_transition_errors = []
        self.validation_checks = {}
        self.patient_trace = {}
        self._pat_by_pid = {}
        self._grp_of = {}
        self.sin_atencion = {}   # pid -> causa (diagnostico/KPI: salidas sin atencion)
        self.completo_ok = set()   # pids que completan el circuito sin haber salido sin atencion
        self.exit_time = {}   # AUDITORIA etapa 12: instante de salida del sistema (alta/abandono) por paciente
        # Flag de routing separado del trace: siempre se necesita, independiente de benchmark_mode
        self._special_dx_pids: set = set()

        self.first_slot_lock = simpy.Resource(env, capacity=1)
        self.reconv = simpy.PriorityResource(env, capacity=self.cfg.reconv_capacity)
        self.agent  = simpy.Resource(env, capacity=self.cfg.agent_capacity)

        self.wait_high, self.wait_mid, self.wait_low = deque(), deque(), deque()
        self.contact_attempts    = defaultdict(int)
        self.ready_for_booking_at= {}
        self.requeue_not_before  = defaultdict(float)
        self.counted_in_cum_wait = set()
        self.cum_removed_total   = 0
        self.cum_removed_by_pri  = {p: 0 for p in Priority}

        self.slot_times = deque()
        self.week_caps_used = defaultdict(lambda: {"long": 0, "short": 0})
        self.published_at = None
        self.earliest_bookable_time = None

        back_total = self.cfg.backlog_low_n + self.cfg.backlog_mid_n + self.cfg.backlog_high_n
        self.cum_wait_total = back_total
        self.att_total_cum  = 0

        self.kpis.ts_time_min.append(0.0)
        self.kpis.ts_cum_wait_total.append(self.cum_wait_total)
        self.kpis.ts_cum_att_total.append(0)
        self.kpis.ts_diff_total.append(self.cum_wait_total)

        self.matrona      = simpy.Resource(env, capacity=self.cfg.matrona_capacity)
        self.post_slot_lock = simpy.PriorityResource(env, capacity=1)
        self.anesthesist  = simpy.Resource(env, capacity=1)
        self.becado       = simpy.Resource(env, capacity=1)

        self.post_control_slots = deque()

        self.post_wait_high_matrona = deque()
        self.post_wait_mid_matrona  = deque()
        self.post_wait_low_matrona  = deque()
        self.post_wait_high_ugd     = deque()
        self.post_wait_mid_ugd      = deque()
        self.post_wait_low_ugd      = deque()

        # Pools de exámenes como listas ordenadas (soportan bisect O(log n))
        self.ugd_us_slots  = []
        self.ugd_us_lock   = simpy.Resource(env, capacity=1)
        self.ugd_lab_slots = []
        self.ugd_lab_lock  = simpy.Resource(env, capacity=1)
        self.mat_us_slots  = []
        self.mat_lab_slots = []
        self.mat_exam_lock = simpy.Resource(env, capacity=1)

        self.preq_queue         = deque()
        self.preq_enq_time      = {}
        self.preq_select_events = {}

        self.surg_queue_len    = 0
        self.surgery_tokens    = simpy.Container(env, init=0, capacity=10**9)
        self.surgery_waiting_open = 0

        self.post_in_process   = set()
        self.post_start_time   = {}
        self.post_entered_cum  = 0
        self.post_completed_cum= 0
        self.post_booked_open  = defaultdict(int)

        env.process(self.weekly_pre_publish_loop())
        env.process(self.weekly_post_publish_loop())
        env.process(self.weekly_ugd_us_slots_loop())
        env.process(self.weekly_ugd_lab_slots_loop())
        env.process(self.weekly_mat_exam_slots_loop())
        env.process(self.preq_weekly_selector_loop())
        env.process(self.weekly_surgery_tokens_loop())

        self._seed_backlog()
        self._seed_post_backlog()
        self.push_post_timeseries_point()

        env.process(self.daily_arrivals())
        env.process(self.agent_dispatcher_first())
        env.process(self.background_agent_calls())
        env.process(self.agent_dispatcher_post_ugd())
        env.process(self.dispatcher_post_matrona())
        env.process(self.daily_monitor_end_of_day())
        env.process(self.record_queue_snapshot_t0())
        env.process(self.weekly_queue_monitor())

    # ── Helpers internos ────────────────────────────────────────────────────
    def _set_patient_state(self, pid, state):
        self.patient_state[pid] = state

    def _mark_active_non_surgery(self, pid, active=True):
        if pid is None:
            return
        if active:
            self.active_non_surgery.add(pid)
        else:
            self.active_non_surgery.discard(pid)

    def _register_patient(self, p: Patient):
        self._pat_by_pid[p.pid] = p
        if self.cfg.benchmark_mode:
            return
        if p.pid not in self.patient_trace:
            self.patient_trace[p.pid] = {
                "pid": p.pid,
                "priority": p.priority,
                "endometriosis": bool(p.endometriosis),
                "t_enqueue": float(p.enqueued_at),
                "first_done_at": None,
                "first_closed_at": None,
                "first_attended_at": None,
                "first_closure_reason": None,
                "post_done_at": None,
                "post_route": None,
                "waitq": defaultdict(float),
                "waitslot": defaultdict(float),
            }

    def _trace_add_waitq(self, pid, key: str, minutes: float):
        self.kpis.add_waitq(key, minutes)
        if self.cfg.benchmark_mode or pid is None:
            return
        tr = self.patient_trace.get(pid)
        if tr:
            tr["waitq"][key] += float(minutes)

    def _trace_add_waitslot(self, pid, key: str, minutes: float):
        self.kpis.add_waitslot(key, minutes)
        if self.cfg.benchmark_mode or pid is None:
            return
        tr = self.patient_trace.get(pid)
        if tr:
            tr["waitslot"][key] += float(minutes)

    def _record_first_closure(self, patient, total_minutes, reason, attended=False):
        pri = patient.priority
        total_minutes  = float(total_minutes)
        backlog_minutes= float(max(0.0, -float(patient.enqueued_at)))
        process_minutes= float(max(0.0, total_minutes - backlog_minutes))

        if reason != 'attended':
            self.exit_time.setdefault(patient.pid, float(self.env.now))
            self.sin_atencion.setdefault(patient.pid, 'primera_' + str(reason))
        self.kpis.total_time_all.append(total_minutes)
        self.kpis.total_time_all_by_pri[pri].append(total_minutes)
        self.kpis.first_closed_total_time_all.append(total_minutes)
        self.kpis.first_closed_total_time_all_by_pri[pri].append(total_minutes)
        self.kpis.first_closed_backlog_time_all.append(backlog_minutes)
        self.kpis.first_closed_process_time_all.append(process_minutes)
        if attended:
            self.kpis.first_attended_total_time_all.append(total_minutes)
            self.kpis.first_attended_total_time_all_by_pri[pri].append(total_minutes)
            self.kpis.first_attended_backlog_time_all.append(backlog_minutes)
            self.kpis.first_attended_process_time_all.append(process_minutes)

        if self.cfg.benchmark_mode:
            return
        tr = self.patient_trace.get(patient.pid)
        if tr:
            tr["first_closed_at"] = float(self.env.now)
            tr["first_closure_reason"] = str(reason)
            if attended:
                tr["first_attended_at"] = float(self.env.now)

    def _resolve_done_event(self, need, outcome):
        if outcome == 'dropped':
            self.sin_atencion.setdefault(need.patient.pid, 'post_' + str(need.kind))
        if not need.done_event.triggered:
            need.done_event.succeed(outcome)

    def _calendar_end_today(self, t, calendar, agent_days=None):
        day = int(t // (24 * 60))
        if calendar == 'work':
            return day * 24 * 60 + self.cfg.work_end_h * 60
        if calendar == 'matrona':
            return day * 24 * 60 + 15 * 60
        if calendar == 'agent':
            return day * 24 * 60 + self.cfg.work_end_h * 60
        raise ValueError(f"Calendario no soportado: {calendar}")

    def _next_with_capacity(self, t, minutes, calendar, agent_days=None):
        while True:
            if calendar == 'work':
                t0 = CAL_UGD.next_work_minute(t)
            elif calendar == 'matrona':
                t0 = CAL_MATRONA.next_work_minute(t)
            elif calendar == 'agent':
                cal = Calendar(start_hour=self.cfg.work_start_h,
                               end_hour=self.cfg.work_end_h,
                               weekdays=frozenset(agent_days or AGENT_BOOKING_WEEKDAYS_FIRST))
                t0 = cal.next_work_minute(t)
            else:
                raise ValueError(f"Calendario no soportado: {calendar}")
            if self._calendar_end_today(t0, calendar, agent_days) - t0 >= minutes - 1e-9:
                return t0
            t = self._calendar_end_today(t0, calendar, agent_days) + 1

    def _service_loop(self, resource, minutes, calendar, pid=None, waitq_key=None, agent_days=None):
        while True:
            t_ready = self._next_with_capacity(self.env.now, minutes, calendar, agent_days)
            if t_ready > self.env.now:
                yield self.env.timeout(t_ready - self.env.now)
            t_q = self.env.now
            with resource.request() as req:
                yield req
                if self._calendar_end_today(self.env.now, calendar, agent_days) - self.env.now >= minutes - 1e-9:
                    if waitq_key:
                        self._trace_add_waitq(pid, waitq_key, self.env.now - t_q)
                    self._mark_active_non_surgery(pid, True)
                    try:
                        yield self.env.timeout(minutes)
                    finally:
                        self._mark_active_non_surgery(pid, False)
                    return
            t_next = self._next_with_capacity(self.env.now + 1, minutes, calendar, agent_days)
            if t_next > self.env.now:
                yield self.env.timeout(t_next - self.env.now)

    def _matrona_fixed(self, minutes, pid=None):
        yield self.env.process(self._service_loop(
            self.matrona, minutes, 'matrona', pid=pid, waitq_key='matrona'))
        self.kpis.post_matrona_time_total += minutes

    def _matrona_work(self, lo, hi, pid=None):
        minutes = float(self.rng.uniform(lo, hi))
        yield from self._matrona_fixed(minutes, pid=pid)

    def _exam_order_offset(self, pid):
        # orden de atencion: prioridad (alta, media, baja) y, dentro de cada una, mayor antiguedad primero.
        # devuelve un desfase en minutos (0.5 a 30.5) para que quien tiene mayor prioridad/antiguedad actue primero
        p = self._pat_by_pid.get(pid)
        if p is None:
            return 15.0
        cls = 0 if p.priority == Priority.HIGH else (1 if p.priority == Priority.MID else 2)
        age_days = max(0.0, (self.env.now - p.enqueued_at) / 1440.0)
        return 0.5 + cls * 10.0 + 9.0 * (1.0 - min(age_days, 700.0) / 700.0)

    def _exam_retry_delay(self, pid):
        # espera hasta la proxima publicacion semanal (lunes 08:00) mas el desfase por prioridad/antiguedad
        import math
        off = self._exam_order_offset(pid)
        base = self.cfg.work_start_h * 60
        k = max(0, math.ceil((self.env.now - base - off) / 10080.0 + 1e-12))
        wake = k * 10080 + base + off
        if wake <= self.env.now:
            wake += 10080
        return wake - self.env.now

    def _book_from_pool(self, pool, lock_res, not_before, waitslot_key, pid=None):
        import bisect
        t_request = self.env.now
        retries = 0
        max_retries = max(1, int(self.cfg.sim_time_min // 10))
        _is_list = isinstance(pool, list)
        if self.cfg.exam_advance_booking and self.env.now == 0.0:
            # solicitudes simultaneas del instante inicial: se ordenan por prioridad y antiguedad
            yield self.env.timeout(self._exam_order_offset(pid))
        while True:
            if self.env.now >= self.cfg.sim_time_min or retries > max_retries:
                log.warning("Pool agotado pid=%s key=%s t=%.0f", pid, waitslot_key, self.env.now)
                return None
            t0 = max(not_before, self.env.now)
            t_q = self.env.now
            with lock_res.request() as req:
                yield req
                self._trace_add_waitq(pid, 'pool_lock', self.env.now - t_q)
                # Descarta slots expirados del frente (pools están ordenados)
                if _is_list:
                    while pool and pool[0] <= self.env.now:
                        pool.pop(0)
                    # Búsqueda binaria O(log n) sobre lista ordenada
                    idx = bisect.bisect_left(pool, t0)
                else:
                    while pool and pool[0] <= self.env.now:
                        pool.popleft()
                    # Búsqueda lineal para deques (appendleft las hace no ordenables con bisect)
                    idx = None
                    for i, s in enumerate(pool):
                        if s >= t0:
                            idx = i
                            break
                    if idx is None:
                        idx = len(pool)
                if idx < len(pool):
                    slot_t = pool[idx]
                    del pool[idx]
                    self._trace_add_waitslot(pid, waitslot_key, slot_t - t_request)
                    return slot_t
            retries += 1
            if self.cfg.exam_advance_booking:
                yield self.env.timeout(self._exam_retry_delay(pid))   # siguiente publicacion semanal, en orden de prioridad/antiguedad
            else:
                yield self.env.timeout(10)  # reintentar cada 10min

    def _endo_p(self, priority: str) -> float:
        if not self.cfg.endo_p_by_priority:
            return self.cfg.endo_p
        if priority == Priority.HIGH: return self.cfg.endo_p_high
        if priority == Priority.MID:  return self.cfg.endo_p_mid
        return self.cfg.endo_p_low

    def _make_patient(self, priority, days_wait, is_backlog):
        pid  = next(self._id_seq)
        enq  = self.env.now - days_wait * 24 * 60
        endo = (self.rng.random() < self._endo_p(priority))
        p    = Patient(pid=pid, priority=priority, days_wait_at_start=days_wait,
                       enqueued_at=enq, is_backlog=is_backlog, endometriosis=endo)
        self.kpis.pre_system_wait_by_pri[priority].append(max(0.0, -enq))
        if is_backlog:
            self.counted_in_cum_wait.add(pid)
        self._register_patient(p)
        self._set_patient_state(pid, 'first_backlog' if is_backlog else 'first_new')
        return p

    def _seed_backlog(self):
        for _ in range(self.cfg.backlog_low_n):
            d = self.rng.uniform(42, 242)
            self.env.process(self.reconversion_pipeline(
                self._make_patient(Priority.LOW, d, True)))
        for _ in range(self.cfg.backlog_mid_n):
            d = draw_backlog_days_mid(self.rng)
            self.env.process(self.reconversion_pipeline(
                self._make_patient(Priority.MID, d, True)))
        for _ in range(self.cfg.backlog_high_n):
            d = draw_backlog_days_high(self.rng)
            self.env.process(self.reconversion_pipeline(
                self._make_patient(Priority.HIGH, d, True)))

    def _seed_post_backlog(self):
        if not self.cfg.seed_post_backlog_at_t0:
            return
        sh = self.cfg.post_init_priority_share
        ph = float(sh.get("high", 0.72))
        pm = float(sh.get("mid",  0.26))
        pl = float(sh.get("low",  max(0.0, 1.0 - ph - pm)))
        tot = ph + pm + pl
        if tot <= 0:
            ph, pm, pl = 0.72, 0.26, 0.02
        ph, pm, pl = ph / tot, pm / tot, pl / tot

        def draw_pr():
            r = self.rng.random()
            if r < ph:     return Priority.HIGH
            if r < ph+pm:  return Priority.MID
            return Priority.LOW

        def new_post_patient(pr):
            d   = draw_post_backlog_wait_days(self.rng, pr, self.cfg.post_backlog_beta_kappa)
            enq = self.env.now - d * 24 * 60
            p   = Patient(pid=next(self._id_seq), priority=pr, days_wait_at_start=d,
                          enqueued_at=enq, is_backlog=True,
                          endometriosis=(self.rng.random() < self._endo_p(pr)))
            self._register_patient(p)
            return p

        for _ in range(int(self.cfg.post_init_preq_n)):
            self._start_post_backlog(new_post_patient(draw_pr()), "preq")
        for _ in range(int(self.cfg.post_init_control_n)):
            self._start_post_backlog(new_post_patient(draw_pr()), "control")
        for _ in range(int(self.cfg.post_init_surgery_waitlist_n)):
            self._start_post_backlog(new_post_patient(draw_pr()), "quir")

    def _start_post_backlog(self, patient: Patient, route: str):
        t_first_end = 0.0
        if t_first_end >= self.cfg.sim_time_min:
            return
        self.kpis.post_entered += 1
        self.kpis.post_entered_by_pri[patient.priority] += 1
        self.post_entered_cum += 1
        self.post_in_process.add(patient.pid)
        self.post_start_time[patient.pid] = t_first_end
        tr = self.patient_trace.get(patient.pid)
        if tr:
            tr['first_done_at'] = float(t_first_end)

        route_map = {
            "control": self.route_control,
            "preq":    self.route_preq,
            "quir":    self.route_surgery_waitlist,
        }
        fn = route_map.get(route, self.route_control)
        self.kpis.post_route_counts[route if route in ("control","preq","quir") else "control"] += 1
        if tr:
            tr['post_route'] = route
        self.env.process(fn(patient))

    def daily_arrivals(self):
        day = 0
        while True:
            if self.env.now >= self.cfg.sim_time_min:
                break
            next_day = (day + 1) * 24 * 60
            # AUDITORIA etapa 1: los ingresos reales ocurren de lunes a viernes (11 de 714 en fin de semana)
            count = draw_daily_arrival_count(self.rng, self.cfg) if ((day % 7) < 5 and day not in CLOSED_DAYS) else 0
            for _ in range(count):
                t_arr = day * 24 * 60 + self.rng.random() * (24 * 60)
                if t_arr < self.cfg.sim_time_min:
                    self.env.process(self.arrival_at(t_arr))
            yield self.env.timeout(next_day - self.env.now)
            day += 1

    def arrival_at(self, t_arr):
        if self.env.now < t_arr:
            yield self.env.timeout(t_arr - self.env.now)

        if self.rng.random() < self.cfg.aps_reject_p:
            log.debug("Paciente rechazado APS en t=%.0f", self.env.now)
            return

        r = self.rng.random()
        if r < 0.00005:
            pr = Priority.LOW
        elif r < (0.00005 + 0.35):
            pr = Priority.MID
        else:
            pr = Priority.HIGH

        endo = (self.rng.random() < self._endo_p(pr))
        p = Patient(pid=next(self._id_seq), priority=pr, days_wait_at_start=0.0,
                    enqueued_at=self.env.now, is_backlog=False, endometriosis=endo)
        self.kpis.pre_system_wait_by_pri[pr].append(0.0)
        self._register_patient(p)
        self._set_patient_state(p.pid, 'first_arrival')
        self.env.process(self.reconversion_pipeline(p))

    def reconversion_pipeline(self, patient):
        sla_deadline = CAL_UGD.add_workdays(self.env.now, self.cfg.reconv_sla_max_wait_workd)
        prio_map = {Priority.HIGH: 0, Priority.MID: 1, Priority.LOW: 2}
        self._set_patient_state(patient.pid, 'waiting_reconversion')

        while True:
            t_ready = self._next_with_capacity(self.env.now, self.cfg.reconv_duration_min, 'work')
            if t_ready > self.env.now:
                yield self.env.timeout(t_ready - self.env.now)
            t_start_wait = self.env.now
            req = self.reconv.request(priority=prio_map[patient.priority])
            got = False
            while self.env.now < sla_deadline:
                res = yield req | self.env.timeout(1)
                if req in res:
                    got = True
                    break
            if not got:
                try:
                    self.reconv.release(req)
                except Exception:
                    pass
                req = self.reconv.request(priority=-1)
                yield req
            if self._calendar_end_today(self.env.now, 'work') - self.env.now >= self.cfg.reconv_duration_min - 1e-9:
                self._trace_add_waitq(patient.pid, 'reconv', self.env.now - t_start_wait)
                self._set_patient_state(patient.pid, 'in_reconversion')
                self._mark_active_non_surgery(patient.pid, True)
                try:
                    yield self.env.timeout(self.cfg.reconv_duration_min)
                finally:
                    self._mark_active_non_surgery(patient.pid, False)
                self.reconv.release(req)
                break
            self.reconv.release(req)

        self._set_patient_state(patient.pid, 'waiting_matrona_first')
        yield self.env.process(self._service_loop(
            self.matrona, self.cfg.matrona_first_review_min, 'matrona',
            pid=patient.pid, waitq_key='matrona'))
        self.kpis.post_matrona_time_total += self.cfg.matrona_first_review_min

        adj = local_adjust_minutes_by_priority(self.rng, patient.priority, self.cfg)
        if adj > 0:
            self._set_patient_state(patient.pid, 'local_adjust_wait')
            yield self.env.timeout(adj)

        # Siempre consumir RNG para mantener secuencia reproducible (independiente de benchmark_mode)
        if patient.pid not in self._special_dx_pids:
            if self.rng.random() < self.cfg.special_dx_share:
                self._special_dx_pids.add(patient.pid)
        tr = self.patient_trace.get(patient.pid)
        if tr:
            tr['special_dx_route'] = patient.pid in self._special_dx_pids

        if patient.pid in self._special_dx_pids:
            if patient.pid not in self.counted_in_cum_wait:
                self.counted_in_cum_wait.add(patient.pid)
                self.cum_wait_total += 1
            self._set_patient_state(patient.pid, 'special_prefirst_route')
            self.env.process(self.special_prefirst_route(patient))
            return

        self.ready_for_booking_at[patient.pid] = self.env.now
        self._set_patient_state(patient.pid, 'waiting_first_booking')
        if patient.priority == Priority.HIGH:
            self.wait_high.append(patient)
        elif patient.priority == Priority.MID:
            self.wait_mid.append(patient)
        else:
            self.wait_low.append(patient)

        if patient.pid not in self.counted_in_cum_wait:
            self.counted_in_cum_wait.add(patient.pid)
            self.cum_wait_total += 1

    def _book_first_consult_slot(self, not_before, pid=None):
        t_request = self.env.now
        while True:
            if self.env.now >= self.cfg.sim_time_min:
                return None
            t0 = max(not_before, self.env.now, self.earliest_bookable_time or 0.0)
            with self.first_slot_lock.request() as req:
                yield req
                while self.slot_times and self.slot_times[0] <= self.env.now:
                    self.slot_times.popleft()
                chosen_idx = None
                slot_t = wk = is_long = None
                for i, s in enumerate(self.slot_times):
                    if s < t0:
                        continue
                    lead_hours = max(0.0, (s - self.env.now) / 60.0)
                    is_long = (lead_hours >= self.cfg.lead_short_hours)
                    wk      = week_index_from_time(s)
                    used    = self.week_caps_used[wk]['long' if is_long else 'short']
                    lim     = self.cfg.weekly_cap_long if is_long else self.cfg.weekly_cap_short
                    if used < lim:
                        chosen_idx = i
                        slot_t = s
                        break
                if chosen_idx is not None:
                    del self.slot_times[chosen_idx]
                    self.week_caps_used[wk]['long' if is_long else 'short'] += 1
                    self._trace_add_waitslot(pid, 'first_appointment_lead', slot_t - t_request)
                    return slot_t
            yield self.env.timeout(10)

    def special_prefirst_route(self, patient):
        tr = self.patient_trace.get(patient.pid)
        if tr:
            tr['special_dx_route'] = True
            tr['special_dx_started_at'] = float(self.env.now)

        def _fail(reason):
            self._set_patient_state(patient.pid, reason)
            tts = self.env.now - patient.enqueued_at
            self._record_first_closure(patient, tts, reason=reason, attended=False)
            self.cum_removed_total += 1
            self.cum_removed_by_pri[patient.priority] += 1

        yield self.env.process(self._matrona_fixed(self.cfg.special_dx_booking_min, pid=patient.pid))
        us_t = yield self.env.process(self._book_from_pool(
            self.mat_us_slots, self.mat_exam_lock,
            not_before=self.env.now + self.cfg.mat_us_lead_days * 24 * 60,
            waitslot_key='mat_us_lead', pid=patient.pid))
        if us_t is None:
            _fail('special_prefirst_failed_us')
            return

        yield self.env.process(self._matrona_fixed(self.cfg.special_dx_booking_min, pid=patient.pid))
        lab_t = yield self.env.process(self._book_from_pool(
            self.mat_lab_slots, self.mat_exam_lock,
            not_before=self.env.now + self.cfg.mat_lab_lead_days * 24 * 60,
            waitslot_key='mat_lab_lead', pid=patient.pid))
        if lab_t is None:
            _fail('special_prefirst_failed_lab')
            return

        exams_ready = max(us_t + self.cfg.mat_us_duration_min,
                          lab_t + self.cfg.mat_lab_duration_min)
        if self.env.now < exams_ready:
            yield self.env.timeout(exams_ready - self.env.now)

        yield self.env.process(self._matrona_fixed(self.cfg.special_dx_booking_min, pid=patient.pid))
        slot_t = yield self.env.process(self._book_first_consult_slot(exams_ready, pid=patient.pid))
        if slot_t is None:
            _fail('special_prefirst_failed_first_slot')
            return

        ready_t = self.ready_for_booking_at.get(patient.pid, patient.enqueued_at)
        self.kpis.agendamiento_by_pri[patient.priority].append(self.env.now - ready_t)
        self.kpis.bookings += 1
        self.kpis.bookings_by_pri[patient.priority] += 1
        booking = Booking(patient=patient, booked_at=self.env.now, slot_time=slot_t,
                          lead_hours=max(0.0, (slot_t - self.env.now) / 60.0))
        self._set_patient_state(patient.pid, 'booked_first_consult_special_dx')
        if tr:
            tr['special_dx_first_booked_at'] = float(self.env.now)
            tr['special_dx_exams_ready_at']  = float(exams_ready)
        self.env.process(self.appointment_event_first(booking))
        if booking.lead_hours >= self.cfg.lead_short_hours:
            self.env.process(self.confirmation_lead_first(booking))

    def pick_patient_first(self):
        """Regla de seleccion de primera consulta (cfg.first_pick_rule):
        'prioridad_antiguedad': prioridad estricta y dentro de ella el mas antiguo (regla original IFORS)
        'prioridad_azar'      : prioridad estricta y dentro de ella al azar
        'prioridad_sesgo_nuevos': prioridad estricta; dentro de ella prob. first_pick_recent_p (0.20) el mas nuevo, si no al azar
        'observada_excel'     : reproduce el comportamiento observado en el Excel (jul-sep 2025): preferencia ponderada por
                                prioridad alta + sesgo del agendador hacia el paciente mas reciente (validada, Mann-Whitney p=0.78)"""
        now = self.env.now
        rule = self.cfg.first_pick_rule
        if rule in ('prioridad_antiguedad', 'prioridad_azar', 'prioridad_sesgo_nuevos'):
            for q in (self.wait_high, self.wait_mid, self.wait_low):
                cand = [p for p in q if self.requeue_not_before.get(p.pid, 0.0) <= now]
                if cand:
                    if rule == 'prioridad_sesgo_nuevos':
                        # prioridad estricta; dentro de ella, con prob. first_pick_recent_p el mas nuevo y si no al azar
                        if self.rng.random() < self.cfg.first_pick_recent_p:
                            return max(cand, key=lambda p: p.enqueued_at)
                        return cand[int(self.rng.randint(len(cand)))]
                    if rule == 'prioridad_azar':
                        return cand[int(self.rng.randint(len(cand)))]
                    return max(cand, key=lambda p: (now - p.enqueued_at))
            return None
        cand = []; w = []
        for q, wt in ((self.wait_high, self.cfg.first_pick_high_weight), (self.wait_mid, 1.0), (self.wait_low, 1.0)):
            for p in q:
                if self.requeue_not_before.get(p.pid, 0.0) <= now:
                    cand.append(p); w.append(wt)
        if not cand:
            return None
        if self.rng.random() < self.cfg.first_pick_recent_p:
            return max(cand, key=lambda p: p.enqueued_at)
        w = np.array(w, dtype=float)
        return cand[int(self.rng.choice(len(cand), p=w / w.sum()))]

    def remove_patient_first(self, p: Patient):
        q = (self.wait_high if p.priority == Priority.HIGH
             else self.wait_mid if p.priority == Priority.MID
             else self.wait_low)
        try:
            q.remove(p)
        except ValueError:
            pass

    def background_agent_calls(self):
        # AUDITORIA etapa 5 (diagrama del servicio): el agente hace ~100 llamadas/semana de 5 min.
        # El modelo explicito genera ~68 (llamadas de contacto); las ~32 restantes (otras llamadas del agente:
        # recordatorios, recontactos, consultas de pacientes) se agregan como carga de fondo que ocupa al agente.
        per_day = self.cfg.extra_agent_calls_per_week / 5.0
        carry = 0.0
        day = 0
        while day * 24 * 60 < self.cfg.sim_time_min:
            if (day % 7) < 5 and day not in CLOSED_DAYS and per_day > 0:
                carry += per_day
                n = int(carry); carry -= n
                start = day * 24 * 60 + self.cfg.work_start_h * 60
                span = (self.cfg.work_end_h - self.cfg.work_start_h) * 60 - 30
                for j in range(n):
                    t = start + (j + 0.5) * span / max(n, 1)
                    self.env.process(self._one_background_call(t))
            yield self.env.timeout((day + 1) * 24 * 60 - self.env.now)
            day += 1

    def _one_background_call(self, t):
        if self.env.now < t:
            yield self.env.timeout(t - self.env.now)
        with self.agent.request() as req:
            yield req
            yield self.env.timeout(self.cfg.contact_attempt_min)
        self.kpis.agent_time_total += self.cfg.contact_attempt_min

    def agent_dispatcher_first(self):
        while True:
            if self.env.now >= self.cfg.sim_time_min:
                break
            t0 = (next_agent_minute(self.env.now, AGENT_BOOKING_WEEKDAYS_FIRST, self.cfg)
                  if self.cfg.agent_limit_to_weekdays
                  else CAL_UGD.next_work_minute(self.env.now))
            if t0 > self.env.now:
                yield self.env.timeout(t0 - self.env.now)

            while self.slot_times and self.slot_times[0] <= self.env.now:
                self.slot_times.popleft()
            if not self.slot_times:
                yield self.env.timeout(5)
                continue

            patient = self.pick_patient_first()
            if patient is None:
                yield self.env.timeout(5)
                continue

            t_ready = self._next_with_capacity(
                self.env.now,
                self.cfg.contact_attempt_min + self.cfg.case_time_short_min,
                'agent', AGENT_BOOKING_WEEKDAYS_FIRST)
            if t_ready > self.env.now:
                yield self.env.timeout(t_ready - self.env.now)

            t_q = self.env.now
            with self.agent.request() as req:
                yield req
                if (self._calendar_end_today(self.env.now, 'agent', AGENT_BOOKING_WEEKDAYS_FIRST)
                        - self.env.now < (self.cfg.contact_attempt_min + self.cfg.case_time_short_min - 1e-9)):
                    continue
                self._trace_add_waitq(patient.pid, 'agent_first', self.env.now - t_q)
                self._set_patient_state(patient.pid, 'contacting_first')
                self._mark_active_non_surgery(patient.pid, True)
                try:
                    yield self.env.timeout(self.cfg.contact_attempt_min)
                finally:
                    self._mark_active_non_surgery(patient.pid, False)
                self.kpis.agent_time_total += self.cfg.contact_attempt_min

                if self.rng.random() < self.cfg.not_contactable_p:
                    self.kpis.not_contactable += 1
                    self.contact_attempts[patient.pid] += 1
                    if self.contact_attempts[patient.pid] >= self.cfg.max_contact_attempts:
                        self.remove_patient_first(patient)
                        self.kpis.unreachable_removed += 1
                        self.cum_removed_total += 1
                        self.cum_removed_by_pri[patient.priority] += 1
                        self._set_patient_state(patient.pid, 'removed_unreachable_first')
                        tts = self.env.now - patient.enqueued_at
                        self._record_first_closure(patient, tts,
                                                   reason='removed_unreachable', attended=False)
                    else:
                        self._set_patient_state(patient.pid, 'waiting_first_booking')
                    continue

                # AUDITORIA etapa 5 (autor): los 3 intentos se cuentan por cada cita; si se logra contactar, el contador se reinicia
                self.contact_attempts[patient.pid] = 0
                earliest_ok = max(self.earliest_bookable_time or 0.0, self.env.now)
                chosen_idx = None
                for i, s in enumerate(self.slot_times):
                    if s >= earliest_ok:
                        chosen_idx = i
                        break
                if chosen_idx is None:
                    yield self.env.timeout(10)
                    continue

                slot_t     = self.slot_times[chosen_idx]
                lead_hours = max(0.0, (slot_t - self.env.now) / 60.0)
                is_long    = (lead_hours >= self.cfg.lead_short_hours)
                wk         = week_index_from_time(slot_t)
                used       = self.week_caps_used[wk]['long' if is_long else 'short']
                lim        = self.cfg.weekly_cap_long if is_long else self.cfg.weekly_cap_short
                if used >= lim:
                    yield self.env.timeout(10)
                    continue

                call_time = self.cfg.case_time_short_min if not is_long else self.cfg.case_time_long_min
                self._set_patient_state(patient.pid, 'booking_first')
                self._mark_active_non_surgery(patient.pid, True)
                try:
                    yield self.env.timeout(call_time)
                finally:
                    self._mark_active_non_surgery(patient.pid, False)
                self.kpis.agent_time_total += call_time

            while self.slot_times and self.slot_times[0] <= self.env.now:
                self.slot_times.popleft()
            if chosen_idx >= len(self.slot_times) or self.slot_times[chosen_idx] != slot_t:
                continue

            # AUDITORIA etapa 6 (diagrama del servicio): cita con <48 h -> 33 % cancela 'a la hora'
            # y el paciente vuelve a la lista de espera (puede reagendar desde la siguiente publicacion)
            if (not is_long) and self.rng.random() < self.cfg.short_cancel_p:
                self.requeue_not_before[patient.pid] = self.next_publish_after_first(self.env.now)
                self.kpis.short_cancel = getattr(self.kpis, 'short_cancel', 0) + 1
                self._set_patient_state(patient.pid, 'waiting_first_booking')
                continue

            del self.slot_times[chosen_idx]
            self.remove_patient_first(patient)
            self.week_caps_used[wk]['long' if is_long else 'short'] += 1

            ready_t = self.ready_for_booking_at.get(patient.pid, patient.enqueued_at)
            self.kpis.agendamiento_by_pri[patient.priority].append(self.env.now - ready_t)
            self.kpis.bookings += 1
            self.kpis.bookings_by_pri[patient.priority] += 1
            self._trace_add_waitslot(patient.pid, 'first_appointment_lead', slot_t - self.env.now)
            booking = Booking(patient=patient, booked_at=self.env.now,
                              slot_time=slot_t, lead_hours=lead_hours)
            self._set_patient_state(patient.pid, 'booked_first_consult')
            self.env.process(self.appointment_event_first(booking))
            if lead_hours >= self.cfg.lead_short_hours:
                self.env.process(self.confirmation_lead_first(booking))

    def _return_first_slot(self, t):
        # devuelve un cupo al pool de primera consulta manteniendo el orden cronologico
        import bisect
        lst = list(self.slot_times)
        bisect.insort(lst, t)
        self.slot_times.clear()
        self.slot_times.extend(lst)

    def confirmation_lead_first(self, booking: Booking):
        t_confirm = booking.slot_time - self.cfg.lead_short_hours * 60
        if self.env.now < t_confirm:
            yield self.env.timeout(t_confirm - self.env.now)
        if booking.result is not None:
            return

        # AUDITORIA etapa 6 (diagrama del servicio): el 22 % que no confirma NO sale del sistema:
        # libera el cupo y vuelve a agendarse (con <48 h de anticipacion)
        if self.rng.random() < self.cfg.confirm_decision_cancel_p:
            p = booking.patient
            self.requeue_not_before[p.pid] = self.env.now
            self.ready_for_booking_at[p.pid] = self.env.now
            if p.priority == Priority.HIGH:   self.wait_high.append(p)
            elif p.priority == Priority.MID:  self.wait_mid.append(p)
            else:                             self.wait_low.append(p)
            if self.env.now < booking.slot_time:
                self._return_first_slot(booking.slot_time)
            booking.result = 'rebook'
            self.kpis.not_confirmed = getattr(self.kpis, 'not_confirmed', 0) + 1
            self._set_patient_state(p.pid, 'waiting_first_booking')

    def appointment_event_first(self, booking: Booking):
        if self.env.now < booking.slot_time:
            yield self.env.timeout(booking.slot_time - self.env.now)
        if booking.result in ('rebook', 'cancel'):
            return
        if self.rng.random() < self.cfg.unused_pct:
            self._set_patient_state(booking.patient.pid, 'first_unused_slot')
            return

        # AUDITORIA etapa 6 (diagrama): bloqueo 32 % y CNU 7 % del total de citas (un solo sorteo)
        r_slot = self.rng.random()
        if r_slot < self.cfg.blocked_pct + self.cfg.cnu_pct:
            if r_slot >= self.cfg.blocked_pct:
                self.kpis.cnu_count += 1
            p = booking.patient
            self.requeue_not_before[p.pid] = self.next_publish_after_first(self.env.now)
            self.ready_for_booking_at[p.pid] = self.env.now
            if p.priority == Priority.HIGH:   self.wait_high.append(p)
            elif p.priority == Priority.MID:  self.wait_mid.append(p)
            else:                             self.wait_low.append(p)
            self._set_patient_state(p.pid, 'waiting_first_booking')
            return

        pri = booking.patient.priority
        self.kpis.wait_before_care_by_pri[pri].append(
            booking.slot_time - booking.patient.enqueued_at)

        day = int(self.env.now // (24 * 60))
        end_of_day = day * 24 * 60 + self.cfg.work_end_h * 60
        if end_of_day - self.env.now < self.cfg.first_consult_duration_min - 1e-9:
            p = booking.patient
            self.requeue_not_before[p.pid] = self.next_publish_after_first(self.env.now)
            self.ready_for_booking_at[p.pid] = self.env.now
            if p.priority == Priority.HIGH:   self.wait_high.append(p)
            elif p.priority == Priority.MID:  self.wait_mid.append(p)
            else:                             self.wait_low.append(p)
            self._set_patient_state(p.pid, 'waiting_first_booking')
            return

        self._set_patient_state(booking.patient.pid, 'in_first_consult')
        self._mark_active_non_surgery(booking.patient.pid, True)
        try:
            yield self.env.timeout(self.cfg.first_consult_duration_min)
        finally:
            self._mark_active_non_surgery(booking.patient.pid, False)

        self.kpis.attended += 1
        self.kpis.attended_by_pri[pri] += 1
        self.kpis.specialist_minutes_used += self.cfg.first_consult_duration_min
        total_time = self.env.now - booking.patient.enqueued_at
        self._record_first_closure(booking.patient, total_time,
                                   reason='attended', attended=True)
        self.att_total_cum += 1
        self._set_patient_state(booking.patient.pid, 'post_started')
        self.start_post_consulta(booking.patient, t_first_end=self.env.now)

    def next_publish_after_first(self, t):
        w = week_index_from_time(t) + 1
        monday_8am = w * 7 * 24 * 60 + self.cfg.work_start_h * 60
        pub_t = CAL_UGD.workdays_before(monday_8am, self.cfg.publish_lead_workdays)
        return CAL_UGD.next_work_minute(max(pub_t, t))

    def start_post_consulta(self, patient, t_first_end):
        if t_first_end >= self.cfg.sim_time_min:
            return
        self.kpis.post_entered += 1
        self.kpis.post_entered_by_pri[patient.priority] += 1
        self.post_entered_cum += 1
        self.post_in_process.add(patient.pid)
        self.post_start_time[patient.pid] = t_first_end
        tr2 = self.patient_trace.get(patient.pid)
        if tr2:
            tr2['first_done_at'] = float(t_first_end)

        # AUDITORIA etapa 7 (autor): tras la primera consulta el 10 % recibe el alta y el 90 % pasa a post primera consulta
        if (patient.pid not in self._special_dx_pids) and self.rng.random() < self.cfg.first_consult_discharge_p:
            self.kpis.post_route_counts['alta'] += 1
            self._grp_of[patient.pid] = 'alta'
            if tr2:
                tr2['post_route'] = 'alta'
            self._complete_post(patient)
            return

        if patient.pid in self._special_dx_pids:
            # AUDITORIA etapa 7 (autor): diagnostico especial -> ruta pre-quirurgica y luego quirurgica
            self.kpis.post_route_counts['preq'] += 1
            self._grp_of[patient.pid] = 'preq'
            if tr2:
                tr2['post_route'] = 'preq'
            self._set_patient_state(patient.pid, 'post_preq_route')
            self.env.process(self.route_preq(patient))
            return

        r = self.rng.random()
        if r < self.cfg.control_share:
            self.kpis.post_route_counts['control'] += 1
            if tr2:
                tr2['post_route'] = 'control'
            self._set_patient_state(patient.pid, 'post_control_route')
            self.env.process(self.route_control(patient))
        elif r < self.cfg.control_share + self.cfg.preq_share:
            self.kpis.post_route_counts['preq'] += 1
            self._grp_of[patient.pid] = 'preq'
            if tr2:
                tr2['post_route'] = 'preq'
            self._set_patient_state(patient.pid, 'post_preq_route')
            self.env.process(self.route_preq(patient))
        else:
            self.kpis.post_route_counts['quir'] += 1
            self._grp_of[patient.pid] = 'quir'
            if tr2:
                tr2['post_route'] = 'quir'
            self._set_patient_state(patient.pid, 'waiting_surgery')
            self.env.process(self.route_quir(patient, from_preq=False))

    def route_control(self, patient):
        requires_labs = (self.rng.random() < self.cfg.control_labs_p)
        source = ('matrona' if self.rng.random() < self.cfg.control_assign_matrona_p
                  else 'ugd')
        self._grp_of[patient.pid] = 'control_' + source   # diagnostico: grupo del paciente

        if source == 'matrona':
            us_t = yield self.env.process(self._book_from_pool(
                self.mat_us_slots, self.mat_exam_lock,
                not_before=self.env.now + self.cfg.mat_us_lead_days * 24 * 60,
                waitslot_key='mat_us_lead', pid=patient.pid))
            if us_t is None:
                self._complete_post(patient)
                return
            us_end = us_t + self.cfg.mat_us_duration_min

            lab_end = None
            if requires_labs:
                lab_t = yield self.env.process(self._book_from_pool(
                    self.mat_lab_slots, self.mat_exam_lock,
                    not_before=self.env.now + self.cfg.mat_lab_lead_days * 24 * 60,
                    waitslot_key='mat_lab_lead', pid=patient.pid))
                if lab_t is None:
                    self._complete_post(patient)
                    return
                lab_end = lab_t + self.cfg.mat_lab_duration_min

            ready_for_control = (max(us_end, lab_end)
                                 if (requires_labs and lab_end is not None)
                                 else us_end)

        else:
            us_t = yield self.env.process(self._book_from_pool(
                self.ugd_us_slots, self.ugd_us_lock,
                not_before=self.env.now,
                waitslot_key='ugd_us_lead', pid=patient.pid))
            if us_t is None:
                self._complete_post(patient)
                return
            us_end = us_t + self.cfg.ugd_us_duration_min
            # CORRECCIÓN: la ruta UGD no reservaba laboratorio aunque requires_labs=True;
            # los cupos ugd_lab_slots se generaban cada semana pero nadie los consumía.
            lab_end = None
            if requires_labs:
                lab_t = yield self.env.process(self._book_from_pool(
                    self.ugd_lab_slots, self.ugd_lab_lock,
                    not_before=self.env.now + self.cfg.ugd_lab_lead_days * 24 * 60,
                    waitslot_key='ugd_lab_lead', pid=patient.pid))
                if lab_t is None:
                    self._complete_post(patient)
                    return
                lab_end = lab_t + self.cfg.ugd_lab_duration_min
            ready_for_control = (max(us_end, lab_end)
                                 if (requires_labs and lab_end is not None)
                                 else us_end)

        done = self.env.event()
        need = PostNeed(
            nid=next(self._post_need_id), patient=patient,
            not_before=ready_for_control, source=source, kind='control',
            requires_labs=requires_labs, requires_us=True,
            empty_repeat_left=(self.cfg.max_empty_control_repeats
                               if source == 'ugd' else 0),   # AUDITORIA etapa 7: la consulta vacia aplica a todo control UGD (falta eco y/o laboratorio)
            rebooks_left=self.cfg.max_control_rebooks,
            queue_priority=patient.priority, done_event=done,
        )
        self._enqueue_need(need)
        self._set_patient_state(patient.pid, 'waiting_post_need_control')
        outcome = yield done
        if outcome != 'attended':
            self._complete_post(patient)
            return
        n_extra = 0
        while (n_extra < self.cfg.control_extra_max
               and self.cfg.control_extra_p > 0
               and self.rng.random() < self.cfg.control_extra_p):
            n_extra += 1
            done2 = self.env.event()
            need2 = PostNeed(
                nid=next(self._post_need_id), patient=patient,
                not_before=self.env.now + self.cfg.control_extra_gap_days * 24 * 60,
                source=source, kind='control',
                requires_labs=False, requires_us=False,
                empty_repeat_left=0, rebooks_left=self.cfg.max_control_rebooks,
                queue_priority=patient.priority, done_event=done2,
            )
            self._enqueue_need(need2)
            self._set_patient_state(patient.pid, 'waiting_post_need_control')
            outcome = yield done2
            if outcome != 'attended':
                self._complete_post(patient)
                return
        yield self.env.process(self._post_discharge_or_monthly(patient))

    def route_preq(self, patient):
        self._grp_of.setdefault(patient.pid, 'preq')
        ev = self.env.event()
        self.preq_select_events[patient.pid] = ev
        self.preq_enq_time[patient.pid] = (
            (self.env.now - patient.days_wait_at_start * 24 * 60)
            if (patient.is_backlog and patient.days_wait_at_start > 0)
            else self.env.now
        )
        self.preq_queue.append(patient)
        self._set_patient_state(patient.pid, 'waiting_preq_selection')
        yield ev

        tr = self.patient_trace.get(patient.pid)
        if tr:
            tr['post_route'] = 'preq'
            tr['entered_preq_at'] = float(self.env.now)

        yield self.env.process(self._matrona_work(
            self.cfg.matrona_review_min_low,
            self.cfg.matrona_review_min_high,
            pid=patient.pid))
        us_t = yield self.env.process(self._book_from_pool(
            self.mat_us_slots, self.mat_exam_lock,
            not_before=self.env.now + self.cfg.mat_us_lead_days * 24 * 60,
            waitslot_key='mat_us_lead', pid=patient.pid))
        lab_t = yield self.env.process(self._book_from_pool(
            self.mat_lab_slots, self.mat_exam_lock,
            not_before=self.env.now + self.cfg.mat_lab_lead_days * 24 * 60,
            waitslot_key='mat_lab_lead', pid=patient.pid))
        if us_t is None or lab_t is None:
            self._complete_post(patient)
            return
        exams_ready = max(us_t + self.cfg.mat_us_duration_min,
                          lab_t + self.cfg.mat_lab_duration_min)

        special_used = False
        while True:
            if (not special_used) and (self.rng.random() < self.cfg.preq_special_treat_p):
                special_used = True
                yield self.env.timeout(self.cfg.preq_special_treat_days * 24 * 60)
                # AUDITORIA etapa 10: tras el tratamiento especial: nuevo laboratorio (matrona),
                # luego revision de matrona y recien despues cupo de control
                lab_t2 = yield self.env.process(self._book_from_pool(
                    self.mat_lab_slots, self.mat_exam_lock,
                    not_before=self.env.now + self.cfg.mat_lab_lead_days * 24 * 60,
                    waitslot_key='mat_lab_lead_preq_treat', pid=patient.pid))
                if lab_t2 is None:
                    self._complete_post(patient)
                    return
                ready2 = lab_t2 + self.cfg.mat_lab_duration_min
                if self.env.now < ready2:
                    yield self.env.timeout(ready2 - self.env.now)
                yield self.env.process(self._matrona_work(
                    self.cfg.matrona_review_min_low,
                    self.cfg.matrona_review_min_high,
                    pid=patient.pid))
                exams_ready = self.env.now
                continue
            done = self.env.event()
            need = PostNeed(
                nid=next(self._post_need_id), patient=patient,
                not_before=exams_ready, source='matrona', kind='preq',
                requires_labs=False, requires_us=False,
                empty_repeat_left=0, rebooks_left=self.cfg.max_control_rebooks,
                queue_priority=patient.priority, done_event=done,
            )
            self._enqueue_need(need)
            self._set_patient_state(patient.pid, 'waiting_post_need_preq')
            outcome = yield done
            if outcome != 'attended':
                self._complete_post(patient)
                return
            break

        if tr:
            tr['preq_completed_at'] = float(self.env.now)
            tr['follows_surgical_path'] = True
            tr['surgical_entry_source'] = 'preq'

        self._set_patient_state(patient.pid, 'transition_preq_to_quir')
        yield self.env.process(self.route_quir(patient, from_preq=True))

    def route_quir(self, patient, from_preq: bool):
        self._grp_of.setdefault(patient.pid, 'quir')
        tr = self.patient_trace.get(patient.pid)
        if from_preq:
            if tr:
                tr['entered_quir_at'] = float(self.env.now)
                tr['surgical_entry_source'] = 'preq'
            self._set_patient_state(patient.pid, 'quir_from_preq')
        else:
            if tr:
                tr['post_route'] = 'quir'
                tr['entered_quir_at'] = float(self.env.now)
                tr['surgical_entry_source'] = 'quir_direct'
            yield self.env.process(self._matrona_work(
                self.cfg.matrona_review_min_low,
                self.cfg.matrona_review_min_high,
                pid=patient.pid))
            us_t = yield self.env.process(self._book_from_pool(
                self.mat_us_slots, self.mat_exam_lock,
                not_before=self.env.now + self.cfg.mat_us_lead_days * 24 * 60,
                waitslot_key='mat_us_lead', pid=patient.pid))
            lab_t = yield self.env.process(self._book_from_pool(
                self.mat_lab_slots, self.mat_exam_lock,
                not_before=self.env.now + self.cfg.mat_lab_lead_days * 24 * 60,
                waitslot_key='mat_lab_lead', pid=patient.pid))
            if us_t is None or lab_t is None:
                self._complete_post(patient)
                return
            exams_ready = max(us_t + self.cfg.mat_us_duration_min,
                              lab_t + self.cfg.mat_lab_duration_min)
            t_follow = exams_ready + 2 * 24 * 60
            if self.env.now < t_follow:
                yield self.env.timeout(t_follow - self.env.now)
            yield self.env.process(self._matrona_fixed(20.0, pid=patient.pid))

        altered = (self.rng.random() < self.cfg.quir_altered_p)
        if altered:
            self.kpis.quir_altered_total += 1
            if self.rng.random() < self.cfg.quir_altered_option_specialist_p:
                self.kpis.quir_altered_treatment += 1
                self._set_patient_state(patient.pid, 'quir_altered_treatment')
                yield self.env.timeout(self.cfg.quir_altered_treatment_days * 24 * 60)

                lab_t2 = yield self.env.process(self._book_from_pool(
                    self.mat_lab_slots, self.mat_exam_lock,
                    not_before=self.env.now + self.cfg.mat_lab_lead_days * 24 * 60,
                    waitslot_key='mat_lab_lead_quir_altered', pid=patient.pid))
                if lab_t2 is None:
                    self._complete_post(patient)
                    return
                ready2 = lab_t2 + self.cfg.mat_lab_duration_min
                if self.env.now < ready2:
                    yield self.env.timeout(ready2 - self.env.now)

                done = self.env.event()
                need = PostNeed(
                    nid=next(self._post_need_id), patient=patient,
                    not_before=self.env.now, source='matrona', kind='quir',
                    requires_labs=False, requires_us=False,
                    empty_repeat_left=0, rebooks_left=self.cfg.max_control_rebooks,
                    queue_priority=patient.priority, done_event=done,
                )
                self._enqueue_need(need)
                self._set_patient_state(patient.pid, 'waiting_post_need_quir')
                outcome = yield done
                if outcome != 'attended':
                    self._complete_post(patient)
                    return
            else:
                self.kpis.quir_altered_anesth += 1
                yield self.env.process(self._matrona_fixed(5.0, pid=patient.pid))
                lead_days = float(self.rng.uniform(
                    self.cfg.anesth_lead_days_min,
                    self.cfg.anesth_lead_days_max))
                t_an = self.env.now + lead_days * 24 * 60
                self._trace_add_waitslot(patient.pid, 'anesth_lead', t_an - self.env.now)
                if self.env.now < t_an:
                    yield self.env.timeout(t_an - self.env.now)
                yield self.env.process(self._service_loop(
                    self.anesthesist, self.cfg.anesth_visit_min, 'work',
                    pid=patient.pid, waitq_key='anesthesist'))
                self.kpis.post_anesth_attended += 1

            yield self.env.process(self._matrona_work(
                self.cfg.matrona_review_min_low,
                self.cfg.matrona_review_min_high,
                pid=patient.pid))
        else:
            yield self.env.process(self._matrona_fixed(20.0, pid=patient.pid))

        self._set_patient_state(patient.pid, 'waiting_surgery')
        t0_surg = self.env.now

        crs_lead = float(self.rng.uniform(
            self.cfg.crs_lead_days_min,
            self.cfg.crs_lead_days_max)) * 24 * 60
        self._trace_add_waitslot(patient.pid, 'crs_lead', crs_lead)
        yield self.env.timeout(crs_lead)

        self.surgery_waiting_open += 1
        yield self.surgery_tokens.get(1)
        self.surgery_waiting_open = max(0, self.surgery_waiting_open - 1)
        self._trace_add_waitslot(patient.pid, 'surgery_wait', self.env.now - t0_surg - crs_lead)
        self._set_patient_state(patient.pid, 'after_surgery')
        yield self.env.process(self._after_surgery(patient))

    def _after_surgery(self, patient):
        req_days = float(self.rng.uniform(
            self.cfg.becado_request_after_surgery_days_min,
            self.cfg.becado_request_after_surgery_days_max))
        t_req = self.env.now + req_days * 24 * 60
        if self.env.now < t_req:
            yield self.env.timeout(t_req - self.env.now)
        t_book = self.env.now + float(self.rng.uniform(
            0, self.cfg.becado_book_within_days)) * 24 * 60
        self._trace_add_waitslot(patient.pid, 'becado_lead', t_book - self.env.now)
        if self.env.now < t_book:
            yield self.env.timeout(t_book - self.env.now)
        yield self.env.process(self._service_loop(
            self.becado, self.cfg.becado_visit_min, 'work',
            pid=patient.pid, waitq_key='becado'))
        self.kpis.post_becado_attended += 1

        done = self.env.event()
        need = PostNeed(
            nid=next(self._post_need_id), patient=patient,
            not_before=self.env.now + 30 * 24 * 60, source='ugd', kind='postop',
            requires_labs=False, requires_us=False,
            empty_repeat_left=0, rebooks_left=self.cfg.max_control_rebooks,
            queue_priority=Priority.HIGH, done_event=done,
        )
        self._enqueue_need(need)
        self._set_patient_state(patient.pid, 'waiting_post_need_postop')
        outcome = yield done
        if outcome != 'attended':
            self._complete_post(patient)
            return
        yield self.env.process(self._post_discharge_or_monthly(patient))

    def route_surgery_waitlist(self, patient):
        self._set_patient_state(patient.pid, 'waiting_surgery')
        t0 = self.env.now

        crs_lead = float(self.rng.uniform(
            self.cfg.crs_lead_days_min,
            self.cfg.crs_lead_days_max)) * 24 * 60
        self._trace_add_waitslot(patient.pid, 'crs_lead', crs_lead)
        yield self.env.timeout(crs_lead)

        self.surgery_waiting_open += 1
        yield self.surgery_tokens.get(1)
        self.surgery_waiting_open = max(0, self.surgery_waiting_open - 1)
        self._trace_add_waitslot(patient.pid, 'surgery_wait', self.env.now - t0 - crs_lead)
        self._set_patient_state(patient.pid, 'after_surgery')
        yield self.env.process(self._after_surgery(patient))

    def _post_discharge_or_monthly(self, patient):
        if not patient.endometriosis:
            self._complete_post(patient)
            return
        if self.rng.random() < 0.10:
            self._complete_post(patient)
            return
        done = self.env.event()
        need = PostNeed(
            nid=next(self._post_need_id), patient=patient,
            not_before=self.env.now + 30 * 24 * 60, source='ugd', kind='monthly',
            requires_labs=False, requires_us=False,
            empty_repeat_left=0, rebooks_left=self.cfg.max_control_rebooks,
            queue_priority=patient.priority, done_event=done,
        )
        self._enqueue_need(need)
        self._set_patient_state(patient.pid, 'waiting_post_need_monthly')
        outcome = yield done
        if outcome != 'attended':
            self._complete_post(patient)
            return
        # AUDITORIA etapa 9 (autor): el paciente queda como circuito completado al entrar al seguimiento
        # cronico (primera consulta mensual); luego consultas cada 6 meses, 2 veces (consumen cupos, no cuentan como circuito)
        self._complete_post(patient)
        self.env.process(self._endo_followups(patient, self.env.now))

    def _endo_followups(self, patient, t_prev):
        for _ in range(int(self.cfg.endo_followup_repeats)):
            done = self.env.event()
            need = PostNeed(
                nid=next(self._post_need_id), patient=patient,
                not_before=t_prev + self.cfg.endo_followup_gap_days * 24 * 60,
                source='ugd', kind='monthly',
                requires_labs=False, requires_us=False,
                empty_repeat_left=0, rebooks_left=self.cfg.max_control_rebooks,
                queue_priority=patient.priority, done_event=done,
            )
            self._enqueue_need(need)
            outcome = yield done
            if outcome != 'attended':
                return
            self.kpis.endo_followups = getattr(self.kpis, 'endo_followups', 0) + 1
            t_prev = self.env.now

    def _complete_post(self, patient):
        if patient.pid not in self.post_in_process:
            return
        self.post_in_process.remove(patient.pid)
        self.kpis.post_completed += 1
        self.kpis.post_completed_by_pri[patient.priority] += 1
        self.post_completed_cum += 1
        t0 = self.post_start_time.get(patient.pid)
        if t0 is not None:
            self.kpis.post_total_time_all.append(self.env.now - t0)
        self.kpis.total_time_full_all.append(self.env.now - patient.enqueued_at)
        if patient.pid not in self.sin_atencion:
            self.completo_ok.add(patient.pid)
        self.exit_time.setdefault(patient.pid, float(self.env.now))
        tr = self.patient_trace.get(patient.pid)
        if tr:
            tr['post_done_at'] = float(self.env.now)
        self._set_patient_state(patient.pid, 'post_completed')

    def _enqueue_need(self, need: PostNeed):
        pr = need.queue_priority
        if need.source == 'matrona':
            if pr == Priority.HIGH:   self.post_wait_high_matrona.append(need)
            elif pr == Priority.MID:  self.post_wait_mid_matrona.append(need)
            else:                     self.post_wait_low_matrona.append(need)
        else:
            if pr == Priority.HIGH:   self.post_wait_high_ugd.append(need)
            elif pr == Priority.MID:  self.post_wait_mid_ugd.append(need)
            else:                     self.post_wait_low_ugd.append(need)

    def _pick_need(self, qH, qM, qL):
        now = self.env.now
        def eligible(q): return [n for n in q if n.not_before <= now]
        for q in (qH, qM, qL):
            cand = eligible(q)
            if cand:
                if self.cfg.post_pick_rule == 'prioridad_sesgo_nuevos':
                    # AUDITORIA etapa 9/12 (usuario: igual que la primera consulta): prioridad estricta; dentro de ella,
                    # con prob. first_pick_recent_p el paciente mas nuevo y si no al azar
                    if self.rng.random() < self.cfg.first_pick_recent_p:
                        return max(cand, key=lambda n: n.patient.enqueued_at)
                    return cand[int(self.rng.randint(len(cand)))]
                return max(cand, key=lambda n: (now - n.patient.enqueued_at))
        return None

    def _remove_need(self, need: PostNeed, qH, qM, qL):
        pr = need.queue_priority
        q = qH if pr == Priority.HIGH else qM if pr == Priority.MID else qL
        try:
            q.remove(need)
        except ValueError:
            pass

    def agent_dispatcher_post_ugd(self):
        while True:
            if self.env.now >= self.cfg.sim_time_min:
                break
            t0 = (next_agent_minute(self.env.now, AGENT_BOOKING_WEEKDAYS_POST, self.cfg)
                  if self.cfg.agent_limit_to_weekdays
                  else CAL_UGD.next_work_minute(self.env.now))
            if t0 > self.env.now:
                yield self.env.timeout(t0 - self.env.now)

            while self.post_control_slots and self.post_control_slots[0] <= self.env.now:
                self.post_control_slots.popleft()
            if not self.post_control_slots:
                yield self.env.timeout(10)
                continue
            need = self._pick_need(
                self.post_wait_high_ugd, self.post_wait_mid_ugd, self.post_wait_low_ugd)
            if need is None:
                yield self.env.timeout(10)
                continue

            t_q_lock = self.env.now
            lock = self.post_slot_lock.request(priority=1)
            yield lock
            self._trace_add_waitq(need.patient.pid, 'post_slot_lock_ugd', self.env.now - t_q_lock)
            try:
                t_ready = self._next_with_capacity(
                    self.env.now,
                    self.cfg.contact_attempt_min + self.cfg.case_time_short_min,
                    'agent', AGENT_BOOKING_WEEKDAYS_POST)
                if t_ready > self.env.now:
                    yield self.env.timeout(t_ready - self.env.now)
                t_q_agent = self.env.now
                with self.agent.request() as req:
                    yield req
                    if (self._calendar_end_today(self.env.now, 'agent', AGENT_BOOKING_WEEKDAYS_POST)
                            - self.env.now < (self.cfg.contact_attempt_min + self.cfg.case_time_short_min - 1e-9)):
                        continue
                    self._trace_add_waitq(need.patient.pid, 'agent_post', self.env.now - t_q_agent)
                    self._mark_active_non_surgery(need.patient.pid, True)
                    try:
                        yield self.env.timeout(self.cfg.contact_attempt_min)
                    finally:
                        self._mark_active_non_surgery(need.patient.pid, False)
                    self.kpis.post_agent_time_total += self.cfg.contact_attempt_min

                    if self.rng.random() < self.cfg.not_contactable_p:
                        self.kpis.not_contactable += 1
                        self.contact_attempts[need.patient.pid] += 1
                        if self.contact_attempts[need.patient.pid] >= self.cfg.max_contact_attempts:
                            self._remove_need(need, self.post_wait_high_ugd,
                                              self.post_wait_mid_ugd, self.post_wait_low_ugd)
                            self.kpis.unreachable_removed += 1
                            self.cum_removed_total += 1
                            self.cum_removed_by_pri[need.patient.priority] += 1
                            self._resolve_done_event(need, 'dropped')
                            self._complete_post(need.patient)
                        else:
                            self._set_patient_state(
                                need.patient.pid, f'waiting_post_need_{need.kind}')
                        continue

                    # AUDITORIA etapa 5/9 (autor): los intentos de contacto se cuentan por cada cita
                    self.contact_attempts[need.patient.pid] = 0
                    earliest_ok = max(self.env.now, need.not_before)
                    chosen_idx = None
                    for i, s in enumerate(self.post_control_slots):
                        if s >= earliest_ok:
                            chosen_idx = i
                            break
                    if chosen_idx is None:
                        yield self.env.timeout(10)
                        continue
                    slot_t     = self.post_control_slots[chosen_idx]
                    lead_hours = max(0.0, (slot_t - self.env.now) / 60.0)
                    is_long    = (lead_hours >= self.cfg.lead_short_hours)
                    call_time  = (self.cfg.case_time_short_min if not is_long
                                  else self.cfg.case_time_long_min)
                    self._mark_active_non_surgery(need.patient.pid, True)
                    try:
                        yield self.env.timeout(call_time)
                    finally:
                        self._mark_active_non_surgery(need.patient.pid, False)
                    self.kpis.post_agent_time_total += call_time

                while self.post_control_slots and self.post_control_slots[0] <= self.env.now:
                    self.post_control_slots.popleft()
                if chosen_idx >= len(self.post_control_slots) or self.post_control_slots[chosen_idx] != slot_t:
                    continue
                del self.post_control_slots[chosen_idx]
                self._remove_need(need, self.post_wait_high_ugd,
                                  self.post_wait_mid_ugd, self.post_wait_low_ugd)
                self.kpis.post_control_bookings += 1
                self.kpis.post_control_bookings_by_source['ugd'] += 1
                self._trace_add_waitslot(
                    need.patient.pid, 'post_control_lead', slot_t - self.env.now)
                self.post_booked_open[need.kind] += 1
                self._set_patient_state(need.patient.pid, f'booked_post_need_{need.kind}')
                self.env.process(self.post_control_appointment_event(need, slot_t))
            finally:
                try:
                    self.post_slot_lock.release(lock)
                except Exception:
                    pass

    def dispatcher_post_matrona(self):
        while True:
            if self.env.now >= self.cfg.sim_time_min:
                break
            t0 = CAL_MATRONA.next_work_minute(self.env.now)
            if t0 > self.env.now:
                yield self.env.timeout(t0 - self.env.now)
            while self.post_control_slots and self.post_control_slots[0] <= self.env.now:
                self.post_control_slots.popleft()
            if not self.post_control_slots:
                yield self.env.timeout(10)
                continue
            need = self._pick_need(self.post_wait_high_matrona,
                                   self.post_wait_mid_matrona,
                                   self.post_wait_low_matrona)
            if need is None:
                yield self.env.timeout(10)
                continue
            t_q_lock = self.env.now
            lock = self.post_slot_lock.request(priority=0)
            yield lock
            self._trace_add_waitq(
                need.patient.pid, 'post_slot_lock_matrona', self.env.now - t_q_lock)
            try:
                yield from self._matrona_fixed(self.cfg.matrona_booking_min,
                                               pid=need.patient.pid)
                earliest_ok = max(self.env.now, need.not_before)
                chosen_idx = None
                slot_t = None
                for i, s in enumerate(self.post_control_slots):
                    if s >= earliest_ok:
                        chosen_idx = i
                        slot_t = s
                        break
                if chosen_idx is None:
                    yield self.env.timeout(10)
                    continue
                while self.post_control_slots and self.post_control_slots[0] <= self.env.now:
                    self.post_control_slots.popleft()
                if chosen_idx >= len(self.post_control_slots) or self.post_control_slots[chosen_idx] != slot_t:
                    continue
                del self.post_control_slots[chosen_idx]
                self._remove_need(need, self.post_wait_high_matrona,
                                  self.post_wait_mid_matrona, self.post_wait_low_matrona)
                self.kpis.post_control_bookings += 1
                self.kpis.post_control_bookings_by_source['matrona'] += 1
                self._trace_add_waitslot(
                    need.patient.pid, 'post_control_lead', slot_t - self.env.now)
                self.post_booked_open[need.kind] += 1
                self._set_patient_state(need.patient.pid, f'booked_post_need_{need.kind}')
                self.env.process(self.post_control_appointment_event(need, slot_t))
            finally:
                try:
                    self.post_slot_lock.release(lock)
                except Exception:
                    pass

    def post_control_appointment_event(self, need, slot_t):
        if self.env.now < slot_t:
            yield self.env.timeout(slot_t - self.env.now)
        self._set_patient_state(need.patient.pid, f'in_post_need_{need.kind}')
        self.post_booked_open[need.kind] = max(0, self.post_booked_open[need.kind] - 1)

        if need.kind in ('control', 'preq') and self.rng.random() < self.cfg.blocked_pct_post_control:   # etapa 10: preq tambien 34 %
            self.kpis.post_control_blocked += 1
            if need.rebooks_left > 0:
                new_need = PostNeed(
                    nid=next(self._post_need_id), patient=need.patient,
                    not_before=self.next_post_publish_after(self.env.now),
                    source=need.source, kind=need.kind,
                    requires_labs=need.requires_labs, requires_us=need.requires_us,
                    empty_repeat_left=need.empty_repeat_left,
                    rebooks_left=need.rebooks_left - 1,
                    queue_priority=need.queue_priority,
                    done_event=need.done_event,
                )
                self._enqueue_need(new_need)
                self._set_patient_state(need.patient.pid, f'waiting_post_need_{need.kind}')
            else:
                self._resolve_done_event(need, 'dropped')
            return

        # AUDITORIA etapa 9 (autor): no presentacion solo cuando la atencion es de matrona
        if need.kind not in ('preq', 'monthly') and need.source == 'matrona' and self.rng.random() < self.cfg.nsp_matrona_p:
            self.kpis.post_control_nsp += 1
            self._mark_active_non_surgery(need.patient.pid, True)
            try:
                yield self.env.timeout(self.cfg.consult_duration_min)
            finally:
                self._mark_active_non_surgery(need.patient.pid, False)
            if need.rebooks_left > 0:
                new_need = PostNeed(
                    nid=next(self._post_need_id), patient=need.patient,
                    not_before=self.next_post_publish_after(self.env.now),
                    source=need.source, kind=need.kind,
                    requires_labs=need.requires_labs, requires_us=need.requires_us,
                    empty_repeat_left=need.empty_repeat_left,
                    rebooks_left=need.rebooks_left - 1,
                    queue_priority=need.queue_priority,
                    done_event=need.done_event,
                )
                self._enqueue_need(new_need)
                self._set_patient_state(need.patient.pid, f'waiting_post_need_{need.kind}')
            else:
                self._resolve_done_event(need, 'dropped')
            return

        if (need.source == 'ugd' and need.kind == 'control'
                and need.empty_repeat_left > 0):
            if self.rng.random() < self.cfg.empty_control_p_ugd:
                self.kpis.post_control_empty += 1
                self._mark_active_non_surgery(need.patient.pid, True)
                try:
                    yield self.env.timeout(self.cfg.consult_duration_min)
                finally:
                    self._mark_active_non_surgery(need.patient.pid, False)
                # AUDITORIA etapa 7 (autor): el control exige ecografia (100 %) y laboratorio (67 %); si falta alguno
                # la consulta es vacia y se vuelven a reservar los examenes requeridos
                us_t = yield self.env.process(self._book_from_pool(
                    self.ugd_us_slots, self.ugd_us_lock,
                    not_before=self.env.now, waitslot_key='ugd_us_lead',
                    pid=need.patient.pid))
                if us_t is None:
                    self._resolve_done_event(need, 'dropped')
                    return
                ready = us_t + self.cfg.ugd_us_duration_min
                if need.requires_labs:
                    lab_t = yield self.env.process(self._book_from_pool(
                        self.ugd_lab_slots, self.ugd_lab_lock,
                        not_before=self.env.now + self.cfg.ugd_lab_lead_days * 24 * 60,
                        waitslot_key='ugd_lab_lead', pid=need.patient.pid))
                    if lab_t is None:
                        self._resolve_done_event(need, 'dropped')
                        return
                    ready = max(ready, lab_t + self.cfg.ugd_lab_duration_min)
                if need.rebooks_left > 0:
                    new_need = PostNeed(
                        nid=next(self._post_need_id), patient=need.patient,
                        not_before=ready, source=need.source, kind=need.kind,
                        requires_labs=need.requires_labs, requires_us=need.requires_us,
                        empty_repeat_left=need.empty_repeat_left - 1,
                        rebooks_left=need.rebooks_left - 1,
                        queue_priority=need.queue_priority,
                        done_event=need.done_event,
                    )
                    self._enqueue_need(new_need)
                    self._set_patient_state(need.patient.pid, f'waiting_post_need_{need.kind}')
                else:
                    self._resolve_done_event(need, 'dropped')
                return

        day = int(self.env.now // (24 * 60))
        end_of_day = day * 24 * 60 + self.cfg.work_end_h * 60
        if end_of_day - self.env.now < self.cfg.consult_duration_min - 1e-9:
            if need.rebooks_left > 0:
                new_need = PostNeed(
                    nid=next(self._post_need_id), patient=need.patient,
                    not_before=self.next_post_publish_after(self.env.now),
                    source=need.source, kind=need.kind,
                    requires_labs=need.requires_labs, requires_us=need.requires_us,
                    empty_repeat_left=need.empty_repeat_left,
                    rebooks_left=need.rebooks_left - 1,
                    queue_priority=need.queue_priority,
                    done_event=need.done_event,
                )
                self._enqueue_need(new_need)
                self._set_patient_state(need.patient.pid, f'waiting_post_need_{need.kind}')
            else:
                self._resolve_done_event(need, 'dropped')
            return

        self._mark_active_non_surgery(need.patient.pid, True)
        try:
            yield self.env.timeout(self.cfg.consult_duration_min)
        finally:
            self._mark_active_non_surgery(need.patient.pid, False)
        self.kpis.post_control_attended += 1
        self.kpis.post_control_att_by_source[need.source] += 1
        self.kpis.post_control_minutes_used += self.cfg.consult_duration_min
        self._resolve_done_event(need, 'attended')

    # ── Loops de publicación de slots ───────────────────────────────────────
    def weekly_pre_publish_loop(self):
        week = 0
        while True:
            week_start = week * 7 * 24 * 60
            if week_start >= self.cfg.sim_time_min:
                break
            monday_8am = week_start + self.cfg.work_start_h * 60
            pub_t = max(0, CAL_UGD.workdays_before(monday_8am, self.cfg.publish_lead_workdays))
            if self.env.now < pub_t:
                yield self.env.timeout(pub_t - self.env.now)

            now = self.env.now
            slots_expired = sum(1 for s in self.slot_times if s < now)
            if not hasattr(self.kpis, 'slots_expired_total'):
                self.kpis.slots_expired_total = 0
            self.kpis.slots_expired_total += slots_expired
            while self.slot_times and self.slot_times[0] < now:
                self.slot_times.popleft()

            self.published_at = now
            self.earliest_bookable_time = now + self.cfg.min_lead_publish_hours * 60

            if self.cfg.use_fixed_weekly_capacity:
                week_capacity_raw = int(self.cfg.fixed_weekly_capacity)
            else:
                week_capacity_raw = int(max(0, round(
                    0.5 + self.rng.gamma(self.cfg.gamma_shape, self.cfg.gamma_scale))))

            day_caps = {d: int(round(week_capacity_raw * self.cfg.day_share.get(d, 0.0)))
                        for d in range(5)}
            diff = week_capacity_raw - sum(day_caps.values())
            order = sorted(day_caps, key=lambda k: self.cfg.day_share.get(k, 0.0), reverse=True)
            i = 0
            while diff != 0 and order:
                k = order[i % len(order)]
                if diff > 0:
                    day_caps[k] += 1; diff -= 1
                elif day_caps[k] > 0:
                    day_caps[k] -= 1; diff += 1
                i += 1

            for d in range(5):
                if (week * 7 + d) in CLOSED_DAYS:
                    continue   # feriado: se pierde la capacidad de ese dia
                cap_d = day_caps[d]
                if cap_d <= 0:
                    continue
                day_begin = week_start + d * 24 * 60
                start = day_begin + self.cfg.work_start_h * 60
                end   = day_begin + self.cfg.work_end_h   * 60
                max_slots = int((end - start) // self.cfg.first_consult_duration_min)
                n = min(cap_d, max_slots)
                if n <= 0:
                    continue
                step = (end - start - self.cfg.first_consult_duration_min) / (n - 1) if n > 1 else 0
                for j in range(n):
                    s = int(start + j * step)
                    if s + self.cfg.first_consult_duration_min <= end and s < self.cfg.sim_time_min:
                        self.slot_times.append(s)

            new_slots_this_week = sum(
                1 for s in self.slot_times
                if week_start <= s < week_start + 7 * 24 * 60
            )
            self.kpis.slot_minutes_published += new_slots_this_week * self.cfg.first_consult_duration_min
            self.week_caps_used[week] = {"long": 0, "short": 0}
            week += 1

    def weekly_post_publish_loop(self):
        week = 0
        while True:
            week_start = week * 7 * 24 * 60
            if week_start >= self.cfg.sim_time_min:
                break
            monday_8am = week_start + self.cfg.work_start_h * 60
            pub_t = max(0, CAL_UGD.workdays_before(monday_8am, self.cfg.publish_lead_workdays))
            if self.env.now < pub_t:
                yield self.env.timeout(pub_t - self.env.now)

            now = self.env.now
            post_slots_expired = sum(1 for s in self.post_control_slots if s < now)
            if not hasattr(self.kpis, 'post_slots_expired_total'):
                self.kpis.post_slots_expired_total = 0
            self.kpis.post_slots_expired_total += post_slots_expired
            while self.post_control_slots and self.post_control_slots[0] < now:
                self.post_control_slots.popleft()

            if self.cfg.use_fixed_post_control_hours:
                week_capacity_raw = int(self.cfg.fixed_post_control_capacity)
            else:
                hours = (self.cfg.post_control_hours_base
                        + self.cfg.post_control_hours_mult
                        * self.rng.beta(self.cfg.post_control_beta_a,
                                        self.cfg.post_control_beta_b))
                week_capacity_raw = int(max(0.0, hours * 60.0) // self.cfg.consult_duration_min)

            day_caps = {d: int(round(week_capacity_raw * self.cfg.day_share_post.get(d, 0.0)))
                        for d in range(5)}
            diff = week_capacity_raw - sum(day_caps.values())
            order = sorted(day_caps, key=lambda k: self.cfg.day_share_post.get(k, 0.0), reverse=True)
            i = 0
            while diff != 0 and order:
                k = order[i % len(order)]
                if diff > 0:
                    day_caps[k] += 1; diff -= 1
                elif day_caps[k] > 0:
                    day_caps[k] -= 1; diff += 1
                i += 1

            for d in range(5):
                if (week * 7 + d) in CLOSED_DAYS:
                    continue   # feriado: se pierde la capacidad de ese dia
                cap_d = day_caps[d]
                if cap_d <= 0:
                    continue
                day_begin = week_start + d * 24 * 60
                start = day_begin + self.cfg.work_start_h * 60
                end   = day_begin + self.cfg.work_end_h   * 60
                max_slots = int((end - start) // self.cfg.consult_duration_min)
                n = min(cap_d, max_slots)
                if n <= 0:
                    continue
                step = (end - start - self.cfg.consult_duration_min) / (n - 1) if n > 1 else 0
                for j in range(n):
                    s = int(start + j * step)
                    if s + self.cfg.consult_duration_min <= end and s < self.cfg.sim_time_min:
                        self.post_control_slots.append(s)

            new_post_slots_this_week = sum(
                1 for s in self.post_control_slots
                if week_start <= s < week_start + 7 * 24 * 60
            )
            self.kpis.post_control_minutes_published += (
                new_post_slots_this_week * self.cfg.consult_duration_min)
            week += 1

    def _gen_exam_week(self, pool, week, per_week, dur):
        week_start = week * 7 * 24 * 60
        if week_start >= self.cfg.sim_time_min:
            return
        per_week = int(per_week)
        per_day = [per_week // 5] * 5
        for i in range(per_week % 5):
            per_day[i] += 1
        for d in range(5):
            if (week * 7 + d) in CLOSED_DAYS:
                continue   # feriado: se pierde la capacidad de ese dia
            n = per_day[d]
            if n <= 0:
                continue
            day_begin = week_start + d * 24 * 60
            start = day_begin + self.cfg.work_start_h * 60
            end   = day_begin + self.cfg.work_end_h   * 60
            # AUDITORIA etapa 8: sin tope de 8 cupos por dia (capacidad en paralelo)
            step = (end - start - dur) / (n - 1) if n > 1 else 0
            for j in range(n):
                s_ = int(start + j * step)
                if s_ + dur <= end and s_ < self.cfg.sim_time_min:
                    pool.append(s_)

    def _exam_slots_driver(self, specs):
        # specs: lista de (pool, cupos_por_semana, duracion_min)
        H = max(0, int(self.cfg.exam_publish_horizon_weeks)) if self.cfg.exam_advance_booking else 0
        if H > 0:
            # publicacion rodante: las semanas 0..H existen desde el inicio y cada lunes se agrega la semana w+H
            for w in range(H + 1):
                for pool, per_week, dur in specs:
                    self._gen_exam_week(pool, w, per_week, dur)
            week = 1
        else:
            week = 0
        while True:
            week_start = week * 7 * 24 * 60
            if week_start >= self.cfg.sim_time_min:
                break
            t_gen = week_start + self.cfg.work_start_h * 60
            if self.env.now < t_gen:
                yield self.env.timeout(t_gen - self.env.now)
            for pool, per_week, dur in specs:
                if H == 0:
                    pool.clear()
                self._gen_exam_week(pool, week + H, per_week, dur)
            week += 1

    def weekly_ugd_us_slots_loop(self):
        eff = int(round(self.cfg.ugd_us_per_week * (1.0 + self.cfg.ugd_us_extra_pct)))
        yield from self._exam_slots_driver([(self.ugd_us_slots, eff, self.cfg.ugd_us_duration_min)])

    def weekly_ugd_lab_slots_loop(self):
        yield from self._exam_slots_driver([(self.ugd_lab_slots, self.cfg.ugd_lab_per_week, self.cfg.ugd_lab_duration_min)])

    def weekly_mat_exam_slots_loop(self):
        yield from self._exam_slots_driver([
            (self.mat_us_slots,  self.cfg.mat_us_per_week,  self.cfg.mat_us_duration_min),
            (self.mat_lab_slots, self.cfg.mat_lab_per_week, self.cfg.mat_lab_duration_min)])

    def weekly_surgery_tokens_loop(self):
        week = 0
        while True:
            week_start = week * 7 * 24 * 60
            if week_start >= self.cfg.sim_time_min:
                break
            total = int(max(0, round(self.cfg.surg_throughput_per_week)))
            day_caps = {d: int(round(total / 5.0)) for d in range(5)}
            diff = total - sum(day_caps.values())
            d = 0
            while diff != 0:
                k = d % 5
                if diff > 0:
                    day_caps[k] += 1; diff -= 1
                elif day_caps[k] > 0:
                    day_caps[k] -= 1; diff += 1
                d += 1
            for d in range(5):
                if (week * 7 + d) in CLOSED_DAYS:
                    continue   # feriado: se pierde la capacidad de ese dia
                t_put = week_start + d * 24 * 60 + self.cfg.work_start_h * 60
                if t_put >= self.cfg.sim_time_min:
                    continue
                if self.env.now < t_put:
                    yield self.env.timeout(t_put - self.env.now)
                n = int(day_caps[d])
                if n > 0:
                    yield self.surgery_tokens.put(n)
            week += 1

    def preq_weekly_selector_loop(self):
        week = 0
        while True:
            week_start = week * 7 * 24 * 60
            if week_start >= self.cfg.sim_time_min:
                break
            t_sel = week_start + self.cfg.work_start_h * 60
            if self.env.now < t_sel:
                yield self.env.timeout(t_sel - self.env.now)
            for _ in range(self.cfg.preq_select_per_week):
                if not self.preq_queue:
                    break
                now = self.env.now
                def rank(p):
                    pr = 0 if p.priority == Priority.HIGH else 1 if p.priority == Priority.MID else 2
                    waited = now - self.preq_enq_time.get(p.pid, now)
                    return (pr, -waited)
                p = min(self.preq_queue, key=rank)
                self.preq_queue.remove(p)
                ev = self.preq_select_events.pop(p.pid, None)
                if ev and not ev.triggered:
                    ev.succeed()
            week += 1

    # ── Monitor y series ────────────────────────────────────────────────────
    def daily_monitor_end_of_day(self):
        def next_close(t):
            day = int(t // (24 * 60))
            while True:
                if day % 7 < 5 and day not in CLOSED_DAYS:
                    close = day * 24 * 60 + self.cfg.work_end_h * 60
                    if close >= t:
                        return close
                day += 1

        t = next_close(self.env.now)
        if t > self.env.now:
            yield self.env.timeout(t - self.env.now)
        while self.env.now < self.cfg.sim_time_min:
            self.push_timeseries_point()
            self.push_post_timeseries_point()
            self._daily_transition_validator()
            nxt = next_close(self.env.now + 1)
            if nxt >= self.cfg.sim_time_min:
                break
            yield self.env.timeout(nxt - self.env.now)

    def _daily_transition_validator(self):
        problems = {}
        for name, res in [('reconv', self.reconv), ('agent', self.agent),
                           ('matrona', self.matrona), ('anesthesist', self.anesthesist),
                           ('becado', self.becado)]:
            if len(res.users) == 0 and len(res.queue) > 0:
                problems[f'{name}_idle_with_queue'] = len(res.queue)
        max_concurrent = self.cfg.agent_capacity + self.cfg.matrona_capacity + self.cfg.reconv_capacity + 2
        if len(self.active_non_surgery) > max_concurrent + 2:
            problems['active_non_surgery_high'] = sorted(self.active_non_surgery)
        if problems:
            self.daily_transition_errors.append(
                {'time': float(self.env.now), 'problems': problems})

    def push_timeseries_point(self):
        if self.cfg.benchmark_mode:
            return
        self.kpis.ts_time_min.append(self.env.now)
        self.kpis.ts_cum_wait_total.append(self.cum_wait_total)
        self.kpis.ts_cum_att_total.append(self.att_total_cum)
        self.kpis.ts_diff_total.append(
            self.cum_wait_total - self.att_total_cum - self.cum_removed_total)

    def push_post_timeseries_point(self):
        if self.cfg.benchmark_mode:
            return
        self.kpis.ts_post_time_min.append(self.env.now)
        self.kpis.ts_post_entered_cum.append(self.post_entered_cum)
        self.kpis.ts_post_completed_cum.append(self.post_completed_cum)
        self.kpis.ts_post_in_process.append(len(self.post_in_process))
        self.kpis.ts_post_control_attended_cum.append(self.kpis.post_control_attended)

    def next_post_publish_after(self, t):
        w = week_index_from_time(t) + 1
        monday_8am = w * 7 * 24 * 60 + self.cfg.work_start_h * 60
        pub_t = CAL_UGD.workdays_before(monday_8am, self.cfg.publish_lead_workdays)
        return CAL_UGD.next_work_minute(max(pub_t, t))

    def first_waiting_now(self):
        return max(0, self.cum_wait_total - self.att_total_cum - self.cum_removed_total)

    def first_queue_only_now(self):
        return len(self.wait_high) + len(self.wait_mid) + len(self.wait_low)

    def _count_needs_kind(self, kind: str) -> int:
        def cnt(q): return sum(1 for n in q if getattr(n, 'kind', None) == kind)
        return (cnt(self.post_wait_high_matrona) + cnt(self.post_wait_mid_matrona) +
                cnt(self.post_wait_low_matrona)  + cnt(self.post_wait_high_ugd) +
                cnt(self.post_wait_mid_ugd)      + cnt(self.post_wait_low_ugd))

    def post_kind_waiting_now(self, kind: str) -> int:
        return int(self._count_needs_kind(kind) + int(self.post_booked_open.get(kind, 0)))

    def _count_control_route_active(self):
        monthly_states = {'waiting_post_need_monthly', 'booked_post_need_monthly',
                          'in_post_need_monthly'}
        return int(sum(1 for pid in self.post_in_process
                       if (self.patient_trace.get(pid, {}).get('post_route') == 'control'
                           and self.patient_state.get(pid, '') not in monthly_states)))

    def _count_quir_route_active(self):
        return int(sum(1 for pid in self.post_in_process
                       if (self.patient_trace.get(pid, {}).get('post_route') == 'quir'
                           or self.patient_trace.get(pid, {}).get('entered_quir_at') is not None)))

    def post_control_waiting_now(self):
        return self._count_control_route_active()

    def preq_waiting_now(self) -> int:
        return int(len(self.preq_queue) + self.post_kind_waiting_now("preq"))

    def quir_waiting_now(self) -> int:
        return self._count_quir_route_active()

    def total_in_system_now(self):
        return int(self.first_waiting_now() + len(self.post_in_process))

    def push_week_snapshot(self, week_idx: int):
        self.kpis.ts_week_idx.append(int(week_idx))
        self.kpis.ts_wl_first.append(int(self.first_waiting_now()))
        self.kpis.ts_wl_control.append(int(self.post_control_waiting_now()))
        self.kpis.ts_wl_preq.append(int(self.preq_waiting_now()))
        self.kpis.ts_wl_quir.append(int(self.quir_waiting_now()))

    def push_month_snapshot(self, month_idx: int):
        self.kpis.ts_month_idx.append(int(month_idx))
        self.kpis.ts_m_wl_first.append(int(self.first_waiting_now()))
        self.kpis.ts_m_wl_control.append(int(self.post_control_waiting_now()))
        self.kpis.ts_m_wl_preq.append(int(self.preq_waiting_now()))
        self.kpis.ts_m_wl_quir.append(int(self.quir_waiting_now()))

    def record_queue_snapshot_t0(self):
        yield self.env.timeout(0)
        self.push_week_snapshot(0)
        self.push_month_snapshot(0)

    def weekly_queue_monitor(self):
        month_idx = 0
        for w in range(self.cfg.weeks_to_simulate):
            day_friday  = w * 7 + 4
            t_fri_close = day_friday * 24 * 60 + self.cfg.work_end_h * 60
            if t_fri_close >= self.cfg.sim_time_min:
                break
            if self.env.now < t_fri_close:
                yield self.env.timeout(t_fri_close - self.env.now)
            week_idx = w + 1
            self.push_week_snapshot(week_idx)
            if week_idx % 4 == 0:
                month_idx += 1
                self.push_month_snapshot(month_idx)

    def finalize_validations(self):
        first_balance_ok = (self.cum_wait_total ==
                            self.att_total_cum + self.cum_removed_total + self.first_waiting_now())
        post_balance_ok  = (self.post_entered_cum ==
                            self.post_completed_cum + len(self.post_in_process))
        no_carryover_ok  = (len(self.daily_transition_errors) == 0)
        self.validation_checks = {
            'first_balance_ok':        bool(first_balance_ok),
            'post_balance_ok':         bool(post_balance_ok),
            'no_daily_carryover_ok':   bool(no_carryover_ok),
        }
        errors = []
        if not first_balance_ok:
            errors.append(
                f"Balance 1ra inconsistente: cum_wait={self.cum_wait_total}, "
                f"att={self.att_total_cum}, removed={self.cum_removed_total}, "
                f"open={self.first_waiting_now()}")
        if not post_balance_ok:
            errors.append(
                f"Balance post inconsistente: entered={self.post_entered_cum}, "
                f"completed={self.post_completed_cum}, in_process={len(self.post_in_process)}")
        if not no_carryover_ok:
            errors.append(
                f"{len(self.daily_transition_errors)} cierres con colas de recursos acumuladas (posible deadlock)")
        if errors:
            for e in errors:
                log.warning("Validación: %s", e)
        return {
            'checks': self.validation_checks,
            'errors': errors,
            'daily_transition_errors': self.daily_transition_errors,
        }


# ========================
# Una réplica
# ========================
# Indice de recursos C(x) (HCMS): promedio de x_i / x_incumbente,i sobre 8 recursos.
# C = 1 son los recursos del incumbente. Los cupos de primera consulta y control del incumbente son la media de sus distribuciones.
_INC_RECURSOS = {'cupos_1ra': 19.9, 'cupos_control': 39.5, 'lab_ugd': 54.0, 'lab_matrona': 25.0,
                 'eco_matrona': 25.0, 'eco_ugd': 25.0, 'matronas': 1.0, 'agentes': 1.0}

def indice_recursos(cfg) -> float:
    x1 = float(cfg.fixed_weekly_capacity) if cfg.use_fixed_weekly_capacity else _INC_RECURSOS['cupos_1ra']
    x2 = float(cfg.fixed_post_control_capacity) if cfg.use_fixed_post_control_hours else _INC_RECURSOS['cupos_control']
    xs = {'cupos_1ra': x1, 'cupos_control': x2, 'lab_ugd': cfg.ugd_lab_per_week, 'lab_matrona': cfg.mat_lab_per_week,
          'eco_matrona': cfg.mat_us_per_week, 'eco_ugd': cfg.ugd_us_per_week,
          'matronas': cfg.matrona_capacity, 'agentes': cfg.agent_capacity}
    return float(sum(xs[k] / _INC_RECURSOS[k] for k in xs) / len(xs))


def run_once(seed_offset=0, cfg: SimConfig = None):
    _res = _run_once_impl(seed_offset, cfg)
    _res["_seed_offset"] = int(seed_offset)
    return _res


def _run_once_impl(seed_offset=0, cfg: SimConfig = None):
    import os as _osc
    _cf = _osc.environ.get('HCMS_COUNT_FILE')   # HCMS: contador de replicas reales (un byte por llamada; append atomico)
    if _cf:
        with open(_cf, 'ab') as _f:
            _f.write(b'1')
    cfg = cfg or CFG
    rng = np.random.RandomState(cfg.random_seed_base + seed_offset)
    random.seed(cfg.random_seed_base + seed_offset)
    env   = simpy.Environment()
    model = ClinicModelAdjusted(env, rng, cfg)
    env.run(until=cfg.sim_time_min)
    validation_info = model.finalize_validations()
    k  = model.kpis
    pt = model.patient_trace

    first_done = [tr for tr in pt.values() if tr.get("first_done_at") is not None]
    post_done  = [tr for tr in pt.values() if tr.get("post_done_at")  is not None]

    FIRST_WAITQ_KEYS    = {"reconv", "agent_first"}
    FIRST_WAITSLOT_KEYS = {"first_appointment_lead"}
    POST_WAITQ_KEYS     = {"agent_post", "matrona", "anesthesist", "becado",
                           "pool_lock", "post_slot_lock_matrona", "post_slot_lock_ugd"}
    POST_WAITSLOT_KEYS  = {"post_control_lead", "mat_us_lead", "mat_lab_lead", "ugd_lab_lead",
                           "ugd_us_lead", "anesth_lead", "becado_lead",
                           "surgery_wait", "mat_lab_lead_quir_altered", "crs_lead"}

    def sum_keys(dct, keys):
        return float(sum(dct.get(k, 0.0) for k in keys))

    pat_first_waitq    = [sum_keys(tr["waitq"],    FIRST_WAITQ_KEYS)    for tr in first_done]
    pat_first_waitslot = [sum_keys(tr["waitslot"], FIRST_WAITSLOT_KEYS) for tr in first_done]
    pat_post_waitq     = [sum_keys(tr["waitq"],    POST_WAITQ_KEYS)     for tr in post_done]
    pat_post_waitslot  = [sum_keys(tr["waitslot"], POST_WAITSLOT_KEYS)  for tr in post_done]
    pat_total_waitq    = [float(sum(tr["waitq"].values()))    for tr in post_done]
    pat_total_waitslot = [float(sum(tr["waitslot"].values())) for tr in post_done]

    def mins_to_days(x): return x / (60 * 24.0)
    def mean(lst): return float(sum(lst) / len(lst)) if lst else 0.0
    def med(lst):  return float(stats.median(lst))   if lst else 0.0

    res = {}
    res["first_bookings"]     = k.bookings
    res["first_attended"]     = k.attended
    res["first_cnu_count"]    = k.cnu_count
    res["post_entered"]       = k.post_entered
    res["post_completed"]     = k.post_completed
    res["post_ctrl_bookings"] = k.post_control_bookings
    res["post_ctrl_attended"] = k.post_control_attended
    res["post_ctrl_blocked"]  = k.post_control_blocked
    res["total_atenciones_first"] = k.attended
    res["total_atenciones_post"]  = k.post_completed
    res["total_atenciones"]       = k.attended + k.post_completed

    res["post_route_control"] = k.post_route_counts.get("control", 0)
    res["post_route_preq"]    = k.post_route_counts.get("preq", 0)
    res["post_route_quir"]    = k.post_route_counts.get("quir", 0)
    res["post_route_alta"]    = k.post_route_counts.get("alta", 0)

    res["quir_altered_total"]      = k.quir_altered_total
    res["quir_altered_treatment"]  = k.quir_altered_treatment
    res["quir_altered_anesth"]     = k.quir_altered_anesth

    res["first_closed_count"]           = len(k.first_closed_total_time_all)
    res["first_attended_tts_count"]     = len(k.first_attended_total_time_all)
    res["tts_first_days_mean"]          = mins_to_days(mean(k.first_closed_total_time_all))
    res["tts_first_days_med"]           = mins_to_days(med(k.first_closed_total_time_all))
    res["tts_first_closed_days_mean"]   = mins_to_days(mean(k.first_closed_total_time_all))
    res["tts_first_closed_days_med"]    = mins_to_days(med(k.first_closed_total_time_all))
    res["tts_first_attended_days_mean"] = mins_to_days(mean(k.first_attended_total_time_all))
    res["tts_first_attended_days_med"]  = mins_to_days(med(k.first_attended_total_time_all))
    res["tts_first_closed_backlog_days_mean"]   = mins_to_days(mean(k.first_closed_backlog_time_all))
    res["tts_first_closed_process_days_mean"]   = mins_to_days(mean(k.first_closed_process_time_all))
    res["tts_first_attended_backlog_days_mean"] = mins_to_days(mean(k.first_attended_backlog_time_all))
    res["tts_first_attended_process_days_mean"] = mins_to_days(mean(k.first_attended_process_time_all))
    res["tts_first_backlog_days_mean"]  = res["tts_first_attended_backlog_days_mean"]
    res["tts_first_process_days_mean"]  = res["tts_first_attended_process_days_mean"]
    res["tts_post_days_mean"]  = mins_to_days(mean(k.post_total_time_all))
    res["tts_full_days_mean"]  = mins_to_days(mean(k.total_time_full_all))
    # AUDITORIA etapa 12: ATS con censura (KPI principal). Todos los pacientes que pasaron por el sistema:
    # salidos -> tiempo hasta la salida; los que siguen -> espera hasta el cierre. Incluye dias ya esperados en backlog.
    H = float(cfg.sim_time_min)
    w_all, w_ini, w_new, n_open = [], [], [], 0
    for pid_, pat_ in model._pat_by_pid.items():
        end_ = model.exit_time.get(pid_)
        if end_ is None:
            end_ = H; n_open += 1
        w_ = end_ - pat_.enqueued_at
        w_all.append(w_)
        (w_ini if pat_.enqueued_at < 0 else w_new).append(w_)
    _g = {}
    for pid_, pat_ in model._pat_by_pid.items():
        _e = model.exit_time.get(pid_, H)
        _g.setdefault(model._grp_of.get(pid_, 'sin_post'), []).append(_e - pat_.enqueued_at)
    res["_ats_cens_por_grupo"] = {g_: (len(v_), mins_to_days(mean(v_))) for g_, v_ in _g.items()}
    _wp = []
    for pid_, pat_ in model._pat_by_pid.items():
        _e = H if pid_ in model.sin_atencion else model.exit_time.get(pid_, H)
        _wp.append(_e - pat_.enqueued_at)
    res["ats_cens_penal_days_mean"] = mins_to_days(mean(_wp))
    res["n_sin_atencion_total"] = len(model.sin_atencion)
    res["n_sin_atencion_primera"] = sum(1 for v_ in model.sin_atencion.values() if v_.startswith('primera_'))
    res["n_sin_atencion_post"] = sum(1 for v_ in model.sin_atencion.values() if v_.startswith('post_'))
    res["circuito_completo_estricto"] = len(model.completo_ok)
    _ex = [model.exit_time[p_] - model._pat_by_pid[p_].enqueued_at for p_ in model.sin_atencion if p_ in model.exit_time]
    res["sin_atencion_espera_media_days"] = mins_to_days(mean(_ex)) if _ex else 0.0
    import os as _os2
    _ref = float(_os2.environ.get("HCMS_ATS_REF", cfg.ats_ref_hcms))
    _mu = float(_os2.environ.get("HCMS_MU", cfg.mu_hcms))
    _lam = float(_os2.environ["HCMS_LAMBDA"]) if "HCMS_LAMBDA" in _os2.environ else _mu * _ref   # lambda en dias por unidad de C
    res["C_recursos"] = indice_recursos(cfg)
    res["J_hcms"] = res["ats_cens_penal_days_mean"] + _lam * (res["C_recursos"] - 1.0)
    res["ats_cens_days_mean"]     = mins_to_days(mean(w_all))
    res["ats_cens_inicial_days"]  = mins_to_days(mean(w_ini))
    res["ats_cens_nuevos_days"]   = mins_to_days(mean(w_new))
    res["n_pacientes_total"]      = len(w_all)
    res["n_abiertos_cierre"]      = n_open
    res["n_salidas_sin_atencion"] = int(k.unreachable_removed)
    # tiempo hasta la primera consulta (con censura), iniciales (416) vs nuevos; excluye la lista post-backlog (1070)
    f_ini, f_new = [], []
    for pid_, pat_ in model._pat_by_pid.items():
        if model.post_start_time.get(pid_) == 0.0:
            continue
        tr_ = model.patient_trace.get(pid_) or {}
        t_att = tr_.get("first_attended_at")
        end_ = float(t_att) if t_att is not None else float(model.exit_time.get(pid_, H))
        w_ = end_ - pat_.enqueued_at
        (f_ini if pat_.enqueued_at < 0 else f_new).append(w_)
    # separacion de la espera: (a) backlog previo (dias ya esperados antes de t=0) y (b) espera dentro de la simulacion hasta la primera consulta
    b_prev, s_all_ini, s_att_ini, s_all_new, s_att_new = [], [], [], [], []
    for pid_, pat_ in model._pat_by_pid.items():
        if model.post_start_time.get(pid_) == 0.0:
            continue
        tr_ = model.patient_trace.get(pid_) or {}
        t_att = tr_.get("first_attended_at")
        end_ = float(t_att) if t_att is not None else float(model.exit_time.get(pid_, H))
        in_sim = end_ - max(0.0, float(pat_.enqueued_at))
        if pat_.enqueued_at < 0:
            b_prev.append(-float(pat_.enqueued_at)); s_all_ini.append(in_sim)
            if t_att is not None: s_att_ini.append(in_sim)
        else:
            s_all_new.append(in_sim)
            if t_att is not None: s_att_new.append(in_sim)
    res["backlog_previo_inicial_days"]        = mins_to_days(mean(b_prev))
    res["espera_sim_primera_inicial_days"]    = mins_to_days(mean(s_all_ini))
    res["espera_sim_primera_inicial_atendidos_days"] = mins_to_days(mean(s_att_ini))
    res["espera_sim_primera_nuevos_days"]     = mins_to_days(mean(s_all_new))
    res["espera_sim_primera_nuevos_atendidos_days"]  = mins_to_days(mean(s_att_new))
    res["n_iniciales_atendidos_primera"] = len(s_att_ini); res["n_nuevos_atendidos_primera"] = len(s_att_new)
    res["t_primera_inicial_days"] = mins_to_days(mean(f_ini))
    res["t_primera_nuevos_days"]  = mins_to_days(mean(f_new))
    res["n_primera_inicial"] = len(f_ini); res["n_primera_nuevos"] = len(f_new)
    # pacientes atendidos (segundo objetivo del frente de Pareto): pacientes distintos con primera consulta atendida
    res["pacientes_atendidos"] = int(k.attended)
    res["pacientes_circuito_completo"] = int(len(model.completo_ok))

    agent_work_total = (total_agent_minutes_until(cfg.sim_time_min, AGENT_BOOKING_WEEKDAYS_FIRST, cfg)
                        if cfg.agent_limit_to_weekdays
                        else CAL_UGD.total_work_minutes_until(cfg.sim_time_min))
    mat_work_total   = CAL_MATRONA.total_work_minutes_until(cfg.sim_time_min)
    res["agent_util_first_pct"]    = (k.agent_time_total / (agent_work_total * max(1, cfg.agent_capacity)) * 100) if agent_work_total else 0.0
    res["agent_util_post_pct"]     = (k.post_agent_time_total / (agent_work_total * max(1, cfg.agent_capacity)) * 100) if agent_work_total else 0.0
    res["agent_util_post_ugd_pct"] = res["agent_util_post_pct"]
    res["matrona_util_post_pct"]   = (k.post_matrona_time_total / (mat_work_total * max(1, cfg.matrona_capacity)) * 100) if mat_work_total else 0.0
    res["matrona_util_pct"]        = res["matrona_util_post_pct"]
    res["spec_util_first_pct"]     = (k.specialist_minutes_used / k.slot_minutes_published * 100) if k.slot_minutes_published else 0.0
    res["spec_util_post_pct"]      = (k.post_control_minutes_used / k.post_control_minutes_published * 100) if k.post_control_minutes_published else 0.0
    res["slots_expired_first"]     = int(getattr(k, 'slots_expired_total', 0))
    res["slots_expired_post"]      = int(getattr(k, 'post_slots_expired_total', 0))

    for key, vals in k.waitq_minutes.items():
        res[f"waitq_{key}_min_mean"] = mean(vals)
    for key, vals in k.waitslot_minutes.items():
        res[f"waitslot_{key}_min_mean"] = mean(vals)

    res["pat_first_waitq_min_mean"]    = mean(pat_first_waitq)
    res["pat_first_waitslot_min_mean"] = mean(pat_first_waitslot)
    res["pat_post_waitq_min_mean"]     = mean(pat_post_waitq)
    res["pat_post_waitslot_min_mean"]  = mean(pat_post_waitslot)
    res["pat_total_waitq_min_mean"]    = mean(pat_total_waitq)
    res["pat_total_waitslot_min_mean"] = mean(pat_total_waitslot)

    res["_pat_total_wait_min"]     = pat_total_waitq
    res["_pat_total_waitslot_min"] = pat_total_waitslot

    res["_tts_first_total_min"]   = list(k.first_attended_total_time_all)
    res["_tts_first_backlog_min"] = list(k.first_attended_backlog_time_all)
    res["_tts_first_proceso_min"] = list(k.first_attended_process_time_all)

    nuevos_min = [
        k.first_attended_process_time_all[i]
        for i in range(len(k.first_attended_backlog_time_all))
        if k.first_attended_backlog_time_all[i] == 0.0
    ]
    res["_tts_first_nuevos_min"] = nuevos_min

    backlog_solo_min = [
        k.first_attended_total_time_all[i]
        for i in range(len(k.first_attended_backlog_time_all))
        if k.first_attended_backlog_time_all[i] > 0.0
    ]
    res["_tts_first_backlog_solo_min"] = backlog_solo_min

    sin_backlog_min = []
    for tr in pt.values():
        if tr.get("first_attended_at") is not None:
            t_enq = float(tr["t_enqueue"])
            t_att = float(tr["first_attended_at"])
            if t_enq > 0:
                mins = t_att - t_enq
                if mins >= 0:
                    sin_backlog_min.append(mins)
    res["_tts_first_sin_backlog_min"] = sin_backlog_min

    res["wl_first_end"]          = model.first_waiting_now()
    res["wl_control_end"]        = model.post_control_waiting_now()
    res["wl_total_end"]          = model.total_in_system_now()
    res["wl_first_queue_only_end"] = model.first_queue_only_now()

    res["validation_first_balance_ok"]      = 1 if validation_info["checks"]["first_balance_ok"]      else 0
    res["validation_post_balance_ok"]       = 1 if validation_info["checks"]["post_balance_ok"]       else 0
    res["validation_no_daily_carryover_ok"] = 1 if validation_info["checks"]["no_daily_carryover_ok"] else 0
    res["validation_error_count"]           = len(validation_info["errors"])
    res["_validation_info"] = validation_info

    res["_ts_wl_week"] = {
        "week": k.ts_week_idx, "wl_first": k.ts_wl_first,
        "wl_control": k.ts_wl_control, "wl_preq": k.ts_wl_preq, "wl_quir": k.ts_wl_quir,
    }
    res["_ts_wl_month"] = {
        "month": k.ts_month_idx, "wl_first": k.ts_m_wl_first,
        "wl_control": k.ts_m_wl_control, "wl_preq": k.ts_m_wl_preq, "wl_quir": k.ts_m_wl_quir,
    }

    post_waitslot_total_by_route = {"control": [], "preq": [], "quir": [], "other": []}
    post_waitslot_comp_by_route  = {r: defaultdict(list) for r in post_waitslot_total_by_route}
    for tr in post_done:
        r = tr.get("post_route") or "other"
        if r not in post_waitslot_total_by_route:
            r = "other"
        total_ws = float(sum(tr["waitslot"].values()))
        post_waitslot_total_by_route[r].append(total_ws)
        for k2, v2 in tr["waitslot"].items():
            post_waitslot_comp_by_route[r][k2].append(float(v2))

    res["_post_waitslot_total_by_route_min"] = post_waitslot_total_by_route
    post_waitslot_comp_mean_by_route = {}
    for r, dct in post_waitslot_comp_by_route.items():
        post_waitslot_comp_mean_by_route[r] = {
            k2: (float(np.mean(vs)) if vs else 0.0) for k2, vs in dct.items()}
    res["_post_waitslot_comp_mean_by_route_min"] = post_waitslot_comp_mean_by_route

    res["_ts_first"] = {
        "t": k.ts_time_min, "cum_wait": k.ts_cum_wait_total,
        "cum_att": k.ts_cum_att_total, "diff": k.ts_diff_total,
    }
    res["_ts_post"] = {
        "t": k.ts_post_time_min, "entered": k.ts_post_entered_cum,
        "completed": k.ts_post_completed_cum, "in_process": k.ts_post_in_process,
        "post_ctrl_att_cum": k.ts_post_control_attended_cum,
    }
    return res


# ========================
# Worker de nivel módulo (REQUERIDO para multiprocessing en Windows y macOS)
# Recibe (seed_offset, cfg_dict) → reconstruye SimConfig → llama run_once
# ========================
def _run_worker(args):
    """
    Wrapper pickleable para ProcessPoolExecutor.
    args = (seed_offset: int, cfg_dict: dict)
    """
    seed_offset, cfg_dict = args
    cfg = SimConfig(**cfg_dict)
    return run_once(seed_offset=seed_offset, cfg=cfg)


def _cfg_to_dict(cfg: SimConfig) -> dict:
    """Serializa SimConfig a dict plano (sin propiedades calculadas)."""
    return dataclasses.asdict(cfg)


# ========================
# Estadísticas
# ========================
def t_critical_975(df: int) -> float:
    if df <= 0:
        return 0.0
    try:
        from scipy.stats import t as student_t
        return float(student_t.ppf(0.975, df))
    except Exception:
        table = {
            1:12.706,2:4.303,3:3.182,4:2.776,5:2.571,6:2.447,7:2.365,8:2.306,
            9:2.262,10:2.228,11:2.201,12:2.179,13:2.160,14:2.145,15:2.131,
            16:2.120,17:2.110,18:2.101,19:2.093,20:2.086,21:2.080,22:2.074,
            23:2.069,24:2.064,25:2.060,26:2.056,27:2.052,28:2.048,29:2.045,
            30:2.042,40:2.021,60:2.000,120:1.980,
        }
        if df in table: return float(table[df])
        if df > 120: return 1.96
        lower = max(k for k in table if k < df)
        upper = min(k for k in table if k > df)
        frac  = (df - lower) / (upper - lower)
        return float(table[lower] + frac * (table[upper] - table[lower]))


def summarize(rep_results):
    keys = []
    for r_ in rep_results:
        for k_, v_ in r_.items():
            if not k_.startswith("_") and k_ not in keys and isinstance(v_, (int, float, np.number)):
                keys.append(k_)
    n    = len(rep_results)
    t95  = t_critical_975(n - 1) if n > 1 else 0.0
    agg  = {}
    for key in keys:
        vals = [r[key] for r in rep_results if key in r]
        mu   = float(np.mean(vals))
        sd   = float(np.std(vals, ddof=1)) if n > 1 else 0.0
        se   = float(sd / np.sqrt(n)) if n > 0 else 0.0
        err  = float(t95 * se) if n > 1 else 0.0
        agg[key] = {
            "mean": mu, "sd": sd, "se": se,
            "sample_error95_z": float(1.96 * se) if n > 1 else 0.0,
            "t_crit_95": float(t95),
            "sample_error95_t": err,
            "ci95_t_low":  float(mu - err),
            "ci95_t_high": float(mu + err),
            "n": int(n),
        }
    return agg


def export_summary_csv(agg: dict, filepath: str):
    import csv
    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['kpi','mean','sd','se','sample_error95_z','t_crit_95',
                    'sample_error95_t','ci95_t_low','ci95_t_high','n'])
        for k in sorted(agg):
            r = agg[k]
            w.writerow([k, r['mean'], r['sd'], r['se'], r['sample_error95_z'],
                        r['t_crit_95'], r['sample_error95_t'],
                        r['ci95_t_low'], r['ci95_t_high'], int(r['n'])])


def export_replications_csv(rep_results, filepath: str):
    import csv
    if not rep_results:
        raise ValueError('rep_results vacío')
    keys = [k for k in rep_results[0] if not k.startswith('_')]
    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(keys)
        for r in rep_results:
            w.writerow([r.get(k) for k in keys])


def export_summary_xlsx(agg: dict, filepath: str):
    try:
        from openpyxl import Workbook
        from openpyxl.utils import get_column_letter
    except Exception as e:
        raise RuntimeError('Instala openpyxl: pip install openpyxl') from e
    wb = Workbook()
    ws = wb.active
    ws.title = 'summary'
    ws.append(['kpi','mean','sd','se','sample_error95_z','t_crit_95',
               'sample_error95_t','ci95_t_low','ci95_t_high','n'])
    for k in sorted(agg):
        r = agg[k]
        ws.append([k, float(r['mean']), float(r['sd']), float(r['se']),
                   float(r['sample_error95_z']), float(r['t_crit_95']),
                   float(r['sample_error95_t']), float(r['ci95_t_low']),
                   float(r['ci95_t_high']), int(r['n'])])
    for col in range(1, 11):
        col_letter = get_column_letter(col)
        max_len = max((len(str(cell.value or '')) for cell in ws[col_letter]), default=10)
        ws.column_dimensions[col_letter].width = min(60, max(10, max_len + 2))
    wb.save(filepath)


def pretty_print(agg, cfg=None):
    cfg = cfg or CFG
    def fmt(s, d=2):
        return (f"{s['mean']:.{d}f} ± {s['sd']:.{d}f} "
                f"| Err95-t {s['sample_error95_t']:.{d}f} | n={s['n']}")

    print(f"\n=== Resultados v3-paralelo ({cfg.weeks_to_simulate} semanas, "
          f"{cfg.replications} réplicas) ===")
    print(f"  Workers utilizados: {cfg.n_workers or multiprocessing.cpu_count()}")

    print("\n-- Volúmenes --")
    print(f"1ra: Agendados {fmt(agg['first_bookings'],0)} | Atendidos {fmt(agg['first_attended'],0)}")
    print(f"CNU 1ra: {fmt(agg['first_cnu_count'],0)}")
    print(f"Post ctrl bloqueado: {fmt(agg['post_ctrl_blocked'],0)}")
    print(f"Post: Ingresan {fmt(agg['post_entered'],0)} | Completan {fmt(agg['post_completed'],0)}")
    print(f"Post ctrl: Agendados {fmt(agg['post_ctrl_bookings'],0)} | Atendidos {fmt(agg['post_ctrl_attended'],0)}")
    print(f"Quirúrgico alterado: total={fmt(agg['quir_altered_total'],0)} "
          f"tto={fmt(agg['quir_altered_treatment'],0)} "
          f"anesth={fmt(agg['quir_altered_anesth'],0)}")

    print("\n-- Tiempos (días) --")
    print(f"TTS 1ra cerrada  : {fmt(agg['tts_first_closed_days_mean'])}")
    print(f"TTS 1ra atendida : {fmt(agg['tts_first_attended_days_mean'])}")
    print(f"  backlog  : {fmt(agg['tts_first_backlog_days_mean'])}")
    print(f"  proceso  : {fmt(agg['tts_first_process_days_mean'])}")
    print(f"TTS post         : {fmt(agg['tts_post_days_mean'])}")
    print(f"TTS total        : {fmt(agg['tts_full_days_mean'])}")

    print("\n-- Utilización (%) --")
    print(f"Agente: 1ra {fmt(agg['agent_util_first_pct'])} | post {fmt(agg['agent_util_post_pct'])}")
    print(f"Matrona: {fmt(agg['matrona_util_post_pct'])}")
    print(f"Especialistas: 1ra {fmt(agg['spec_util_first_pct'])} | post {fmt(agg['spec_util_post_pct'])}")

    print("\n-- Listas de espera al final --")
    print(f"1ra consulta : {fmt(agg['wl_first_end'],0)}")
    print(f"Control post : {fmt(agg['wl_control_end'],0)}")
    print(f"Total sistema: {fmt(agg['wl_total_end'],0)}")


# ========================
# Plots (sin cambios)
# ========================
def plot_one_run(run_result, agg=None):
    import matplotlib
    try:
        matplotlib.use("TkAgg")
    except Exception:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    def mu(key, default=0.0):
        if agg and key in agg:
            return float(agg[key]['mean'])
        return float(run_result.get(key, default))

    plt.rcParams['figure.autolayout'] = True
    plt.rcParams['figure.figsize']    = (12, 5)

    ts1 = run_result.get("_ts_first", {})
    tsp = run_result.get("_ts_post",  {})

    if ts1.get("t"):
        x1 = [t / (60 * 24.0) for t in ts1["t"]]
        plt.figure()
        plt.plot(x1, ts1.get("cum_wait", []), label="Acum. en espera")
        plt.plot(x1, ts1.get("cum_att",  []), label="Acum. atendidos")
        plt.plot(x1, ts1.get("diff",     []), label="Diferencia")
        plt.xlabel("Día"); plt.ylabel("Pacientes")
        plt.title("Primera consulta: acumulados")
        plt.grid(True); plt.legend()

    if tsp.get("t"):
        xp = [t / (60 * 24.0) for t in tsp["t"]]
        plt.figure()
        plt.plot(xp, tsp.get("entered",    []), label="Post: ingresan")
        plt.plot(xp, tsp.get("completed",  []), label="Post: completan")
        plt.plot(xp, tsp.get("in_process", []), label="Post: en proceso")
        plt.xlabel("Día"); plt.ylabel("Pacientes")
        plt.title("Post-consulta: flujo")
        plt.grid(True); plt.legend()

    tsw = run_result.get("_ts_wl_week", {})
    if tsw.get("week"):
        plt.figure()
        plt.plot(tsw["week"], tsw["wl_first"],   label="1ra consulta")
        plt.plot(tsw["week"], tsw["wl_control"],  label="Control")
        plt.plot(tsw["week"], tsw["wl_preq"],     label="Prequirúrgico")
        plt.plot(tsw["week"], tsw["wl_quir"],     label="Quirúrgico")
        plt.xlabel("Semana"); plt.ylabel("Pacientes en espera")
        plt.title("Listas de espera por semana")
        plt.grid(True); plt.legend()

    plt.figure()
    labels = ["Agente 1ra", "Agente post", "Matrona", "Esp. 1ra", "Esp. post"]
    vals   = [mu("agent_util_first_pct"), mu("agent_util_post_pct"),
              mu("matrona_util_post_pct"), mu("spec_util_first_pct"), mu("spec_util_post_pct")]
    plt.bar(labels, vals)
    plt.ylabel("%"); plt.title("Utilización de recursos")
    plt.grid(True, axis="y"); plt.xticks(rotation=20, ha="right")

    plt.figure()
    labels = ["Espera 1ra", "Control", "Total"]
    vals   = [mu("wl_first_end"), mu("wl_control_end"), mu("wl_total_end")]
    plt.bar(labels, vals)
    plt.ylabel("Pacientes"); plt.title("Listas de espera — fin horizonte")
    plt.grid(True, axis="y")

    plt.show(block=True)


# ========================
# Main — versión paralelizada
# ========================
def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    cfg = CFG

    # Determinar número de workers
    n_workers = cfg.n_workers if cfg.n_workers > 0 else multiprocessing.cpu_count()
    n_workers = min(n_workers, cfg.replications)   # no más workers que réplicas

    log.info(
        "Iniciando simulación paralela: %d semanas, %d réplicas, %d workers",
        cfg.weeks_to_simulate, cfg.replications, n_workers,
    )

    # Serializar cfg una sola vez
    cfg_dict = _cfg_to_dict(cfg)

    # Construir lista de argumentos: (seed_offset, cfg_dict)
    tasks = [(r, cfg_dict) for r in range(cfg.replications)]

    # ── Ejecución paralela ──────────────────────────────────────────────────
    # ProcessPoolExecutor usa 'spawn' en Windows/macOS y 'fork' en Linux.
    # El guard if __name__ == "__main__" es OBLIGATORIO en Windows/macOS
    # para evitar que los workers relancen main() recursivamente.
    rep_results = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=n_workers) as executor:
        futures = {executor.submit(_run_worker, task): task[0] for task in tasks}
        for future in concurrent.futures.as_completed(futures):
            seed = futures[future]
            try:
                result = future.result()
                rep_results.append(result)
                log.info("Réplica %d completada (%d/%d)", seed, len(rep_results), cfg.replications)
            except Exception as exc:
                log.error("Réplica %d falló: %s", seed, exc)

    if not rep_results:
        log.error("Ninguna réplica completó exitosamente.")
        return

    # Reordenar por seed para reproducibilidad del primer plot
    # (las futures completan en orden arbitrario)
    rep_results.sort(key=lambda r: r.get("_seed_offset", 0))

    agg = summarize(rep_results)

    for fn, path in [(export_summary_csv,       'kpi_summary.csv'),
                     (export_replications_csv,  'kpi_replications.csv'),
                     (export_summary_xlsx,       'kpi_summary.xlsx')]:
        try:
            fn(agg, path) if 'rep' not in path else fn(rep_results, path)
            log.info("Exportado: %s", path)
        except Exception as e:
            log.warning("No pudo exportar %s: %s", path, e)

    pretty_print(agg, cfg=cfg)
    plot_one_run(rep_results[0], agg=agg)


# ── Guard obligatorio para multiprocessing en Windows y macOS ───────────────
if __name__ == "__main__":
    main()
