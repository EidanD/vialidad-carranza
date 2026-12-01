from fastapi import FastAPI, Form, File, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from typing import Optional
from datetime import datetime
import heapq
import json
import math
import os
import shutil
import uuid
from html import escape

app = FastAPI(title="Vialidad Carranza")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
IS_VERCEL = bool(os.environ.get("VERCEL"))

# Rutas de lectura inicial (archivos ya incluidos en tu repositorio)
SEED_DATA_FILE = os.path.join(BASE_DIR, "datos_baches.json")
SEED_ASISTENCIA_FILE = os.path.join(BASE_DIR, "asistencia_cuadrillas.json")

# Rutas donde Python puede escribir en tiempo de ejecución (/tmp en Vercel)
WRITABLE_DIR = "/tmp" if IS_VERCEL else BASE_DIR
EVIDENCIAS_DIR = os.path.join("/tmp", "evidencias") if IS_VERCEL else os.path.join(STATIC_DIR, "evidencias")
DATA_FILE = os.path.join(WRITABLE_DIR, "datos_baches.json")
ASISTENCIA_FILE = os.path.join(WRITABLE_DIR, "asistencia_cuadrillas.json")

os.makedirs(EVIDENCIAS_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
if IS_VERCEL:
    app.mount("/static/evidencias", StaticFiles(directory=EVIDENCIAS_DIR), name="evidencias")

if IS_VERCEL:
    if os.path.exists(SEED_DATA_FILE) and not os.path.exists(DATA_FILE):
        shutil.copyfile(SEED_DATA_FILE, DATA_FILE)
    if os.path.exists(SEED_ASISTENCIA_FILE) and not os.path.exists(ASISTENCIA_FILE):
        shutil.copyfile(SEED_ASISTENCIA_FILE, ASISTENCIA_FILE)

CREDENCIALES_TRABAJADORES = {
    "cuadrilla1": {"pass": "vc2027", "nombre": "Cuadrilla Centro 1", "rol": "Jefe de Brigada", "turno": "Matutino (07:00 - 15:00)"},
    "brigada_norte": {"pass": "carranza1", "nombre": "Brigada Norte (AICM)", "rol": "Operador de Bacheo", "turno": "Matutino (07:00 - 15:00)"},
    "brigada_sur": {"pass": "carranza2", "nombre": "Brigada Sur (Balbuena)", "rol": "Técnico de Compactación", "turno": "Vespertino (14:00 - 22:00)"},
    "supervisor": {"pass": "obra2027", "nombre": "Supervisor General VC", "rol": "Supervisor de Zona", "turno": "Mixto (08:00 - 17:00)"},
    "eidan": {"pass": "1234", "nombre": "Eidan García", "rol": "Coordinador de Operación", "turno": "Matutino (07:00 - 15:00)"}
}

rejilla_hash = {}
max_heap = []
registro_baches = {}
bitacora_trabajadores = []

META_DIARIA_BACHES = 6
BASE_OPERATIVA = (19.4195, -99.1130)

NIVELES_VISUALES = {
    1: {
        "nombre": "1. Grieta",
        "titulo": "Grieta Superficial",
        "desc": "Fisura leve sin hundimiento",
        "color": "#10B981",
        "L": 0.45, "W": 0.35, "h": 0.025,
        "prof_norm": 0.21,
        "peso_bache": 0.15
    },
    2: {
        "nombre": "2. Chico",
        "titulo": "Bache Chico",
        "desc": "Hundimiento menor (~4 cm)",
        "color": "#3B82F6",
        "L": 0.54, "W": 0.43, "h": 0.041,
        "prof_norm": 0.34,
        "peso_bache": 0.35
    },
    3: {
        "nombre": "3. Mediano",
        "titulo": "Bache Mediano",
        "desc": "Grava suelta (~6 cm)",
        "color": "#E6950A",
        "L": 0.96, "W": 0.71, "h": 0.064,
        "prof_norm": 0.53,
        "peso_bache": 0.60
    },
    4: {
        "nombre": "4. Profundo",
        "titulo": "Bache Profundo",
        "desc": "Golpea llantas (~8 cm)",
        "color": "#F97316",
        "L": 1.45, "W": 0.92, "h": 0.082,
        "prof_norm": 0.68,
        "peso_bache": 0.82
    },
    5: {
        "nombre": "5. Cráter",
        "titulo": "Cráter / Riesgo Alto",
        "desc": "Hundimiento crítico (>10 cm)",
        "color": "#DC2626",
        "L": 1.86, "W": 1.10, "h": 0.105,
        "prof_norm": 0.88,
        "peso_bache": 1.00
    }
}

CONDICIONES_ZONA = {
    "Calz. Ignacio Zaragoza (Metro Gómez Farías)": {
        "tipo_terreno": "Suelo lacustre / Solonchak-arcilla",
        "terreno_simple": "Suelo blando y húmedo",
        "subsuelo_norm": 0.92,
        "siniestralidad_norm": 0.88,
        "transporte_norm": 0.95,
        "equidad_norm": 0.65,
        "antiguedad_norm": 0.70,
        "lluvia_frecuente": True,
        "coladera_cerca": True,
        "zona_inundable": True,
        "es_avenida": True
    },
    "Av. Fray Servando Teresa de Mier (Sede Alcaldía)": {
        "tipo_terreno": "Transición Feozem / drenaje mixto",
        "terreno_simple": "Zona con drenaje mixto",
        "subsuelo_norm": 0.68,
        "siniestralidad_norm": 0.72,
        "transporte_norm": 0.85,
        "equidad_norm": 0.55,
        "antiguedad_norm": 0.60,
        "lluvia_frecuente": True,
        "coladera_cerca": True,
        "zona_inundable": False,
        "es_avenida": True
    },
    "Av. Cecilio Robelo (Hospital General Balbuena)": {
        "tipo_terreno": "Suelo Feozem / sub-base media",
        "terreno_simple": "Suelo firme con drenaje cercano",
        "subsuelo_norm": 0.58,
        "siniestralidad_norm": 0.66,
        "transporte_norm": 0.75,
        "equidad_norm": 0.50,
        "antiguedad_norm": 0.55,
        "lluvia_frecuente": False,
        "coladera_cerca": True,
        "zona_inundable": False,
        "es_avenida": False
    },
    "Eje 1 Norte Av. Hangares (Acceso AICM T1)": {
        "tipo_terreno": "Suelo Solonchak / alta humedad",
        "terreno_simple": "Suelo húmedo de tránsito pesado",
        "subsuelo_norm": 0.90,
        "siniestralidad_norm": 0.84,
        "transporte_norm": 0.92,
        "equidad_norm": 0.62,
        "antiguedad_norm": 0.75,
        "lluvia_frecuente": True,
        "coladera_cerca": True,
        "zona_inundable": True,
        "es_avenida": True
    },
    "Av. Genaro García (Jardín Balbuena)": {
        "tipo_terreno": "Feozem estable / colonia",
        "terreno_simple": "Suelo estable de colonia",
        "subsuelo_norm": 0.45,
        "siniestralidad_norm": 0.42,
        "transporte_norm": 0.50,
        "equidad_norm": 0.48,
        "antiguedad_norm": 0.40,
        "lluvia_frecuente": False,
        "coladera_cerca": False,
        "zona_inundable": False,
        "es_avenida": False
    }
}

REPORTES_INICIALES = [
    {
        "id": "VC-101", "corredor": "Calz. Ignacio Zaragoza (Metro Gómez Farías)",
        "lat": 19.4158, "lon": -99.0902, "nivel": 5, "entorno": "escuela_hosp",
        "L_real": 1.83, "W_real": 0.87, "h_real": 0.11, "n_reportes": 6, "estado": "Pendiente",
        "notas": "Carril de baja velocidad cerca de parada", "registrado_por": "Cuadrilla Norte",
        "foto_terminado": None
    },
    {
        "id": "VC-102", "corredor": "Av. Fray Servando Teresa de Mier (Sede Alcaldía)",
        "lat": 19.4192, "lon": -99.1135, "nivel": 4, "entorno": "escuela_hosp",
        "L_real": 1.44, "W_real": 1.17, "h_real": 0.08, "n_reportes": 4, "estado": "En Ruta",
        "notas": "Zona escolar y cruce peatonal", "registrado_por": "Cuadrilla Centro",
        "foto_terminado": None
    },
    {
        "id": "VC-103", "corredor": "Av. Cecilio Robelo (Hospital General Balbuena)",
        "lat": 19.4235, "lon": -99.1148, "nivel": 3, "entorno": "escuela_hosp",
        "L_real": 0.96, "W_real": 0.71, "h_real": 0.06, "n_reportes": 3, "estado": "En Ruta",
        "notas": "Acceso a ambulancias y pacientes", "registrado_por": "Cuadrilla Centro",
        "foto_terminado": None
    },
    {
        "id": "VC-104", "corredor": "Eje 1 Norte Av. Hangares (Acceso AICM T1)",
        "lat": 19.4352, "lon": -99.0885, "nivel": 5, "entorno": "avenida",
        "L_real": 1.86, "W_real": 1.10, "h_real": 0.10, "n_reportes": 8, "estado": "En Ruta",
        "notas": "Alto flujo vehicular continuo", "registrado_por": "Cuadrilla Oriente",
        "foto_terminado": None
    },
    {
        "id": "VC-105", "corredor": "Av. Genaro García (Jardín Balbuena)",
        "lat": 19.4165, "lon": -99.1065, "nivel": 2, "entorno": "colonia",
        "L_real": 0.54, "W_real": 0.43, "h_real": 0.04, "n_reportes": 1, "estado": "Reparado",
        "notas": "Atendido en turno matutino", "registrado_por": "Cuadrilla Sur",
        "foto_terminado": None
    }
]


def fecha_hoy_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def hora_actual_str() -> str:
    return datetime.now().strftime("%H:%M")


def guardar_asistencia_en_disco():
    try:
        with open(ASISTENCIA_FILE, "w", encoding="utf-8") as f:
            json.dump(bitacora_trabajadores, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def inicializar_bitacora_trabajadores():
    global bitacora_trabajadores
    hoy = fecha_hoy_str()
    if os.path.exists(ASISTENCIA_FILE):
        try:
            with open(ASISTENCIA_FILE, "r", encoding="utf-8") as f:
                cargados = json.load(f)
            if isinstance(cargados, list):
                bitacora_trabajadores = cargados
        except Exception:
            bitacora_trabajadores = []

    if not any(item.get("fecha") == hoy for item in bitacora_trabajadores):
        bitacora_trabajadores.extend([
            {
                "fecha": hoy,
                "usuario": "brigada_norte",
                "nombre": "Carlos Mendoza (Brigada Norte)",
                "cuadrilla": "Cuadrilla Alfa - Zona AICM",
                "turno": "Matutino (07:00 - 15:00)",
                "hora_entrada": "07:05",
                "baches_atendidos": 2,
                "estatus_jornada": "En campo"
            },
            {
                "fecha": hoy,
                "usuario": "brigada_sur",
                "nombre": "Roberto Salazar (Brigada Sur)",
                "cuadrilla": "Cuadrilla Beta - Zona Balbuena",
                "turno": "Matutino (07:00 - 15:00)",
                "hora_entrada": "07:12",
                "baches_atendidos": 1,
                "estatus_jornada": "En campo"
            },
            {
                "fecha": hoy,
                "usuario": "supervisor",
                "nombre": "Ing. Laura Vázquez (Supervisión)",
                "cuadrilla": "Supervisión General VC",
                "turno": "Mixto (08:00 - 17:00)",
                "hora_entrada": "08:00",
                "baches_atendidos": 3,
                "estatus_jornada": "Activo"
            }
        ])
        guardar_asistencia_en_disco()


def registrar_entrada_trabajador(usuario: str, turno_elegido: Optional[str] = None, cuadrilla_elegida: Optional[str] = None):
    hoy = fecha_hoy_str()
    u_clean = usuario.strip().lower()
    perfil = CREDENCIALES_TRABAJADORES.get(u_clean, {
        "nombre": usuario.strip(),
        "rol": "Operador de Cuadrilla",
        "turno": "Matutino (07:00 - 15:00)"
    })
    turno_final = turno_elegido.strip() if (turno_elegido and turno_elegido.strip()) else perfil["turno"]
    cuadrilla_final = cuadrilla_elegida.strip() if (cuadrilla_elegida and cuadrilla_elegida.strip()) else perfil["nombre"]

    for reg in bitacora_trabajadores:
        if reg["fecha"] == hoy and reg["usuario"].lower() == u_clean:
            if turno_elegido:
                reg["turno"] = turno_final
            if cuadrilla_elegida:
                reg["cuadrilla"] = cuadrilla_final
            reg["estatus_jornada"] = "En sesión activa"
            guardar_asistencia_en_disco()
            return reg

    nuevo_reg = {
        "fecha": hoy,
        "usuario": u_clean,
        "nombre": f"{usuario.strip()} ({perfil['rol']})",
        "cuadrilla": cuadrilla_final,
        "turno": turno_final,
        "hora_entrada": hora_actual_str(),
        "baches_atendidos": 0,
        "estatus_jornada": "En sesión activa"
    }
    bitacora_trabajadores.insert(0, nuevo_reg)
    guardar_asistencia_en_disco()
    return nuevo_reg


def distancia_euclidiana_km(p1, p2) -> float:
    d_lat = (p1[0] - p2[0]) * 111.1
    d_lon = (p1[1] - p2[1]) * 105.5
    return math.hypot(d_lat, d_lon)


def obtener_condiciones_terreno(corredor: str, lluvia_activa: bool = False):
    base = CONDICIONES_ZONA.get(corredor, {
        "tipo_terreno": "Suelo urbano de Venustiano Carranza",
        "terreno_simple": "Calle urbana habitual",
        "subsuelo_norm": 0.60,
        "siniestralidad_norm": 0.55,
        "transporte_norm": 0.65,
        "equidad_norm": 0.50,
        "antiguedad_norm": 0.50,
        "lluvia_frecuente": False,
        "coladera_cerca": False,
        "zona_inundable": False,
        "es_avenida": True
    })
    lluvia_efectiva = bool(base["lluvia_frecuente"] or lluvia_activa)
    return {
        "tipo_terreno": base["tipo_terreno"],
        "terreno_simple": base["terreno_simple"],
        "subsuelo_norm": base["subsuelo_norm"],
        "siniestralidad_norm": base["siniestralidad_norm"],
        "transporte_norm": base["transporte_norm"],
        "equidad_norm": base["equidad_norm"],
        "antiguedad_norm": base["antiguedad_norm"],
        "lluvia_frecuente": lluvia_efectiva,
        "coladera_cerca": bool(base["coladera_cerca"]),
        "zona_inundable": bool(base["zona_inundable"]),
        "es_avenida": bool(base["es_avenida"])
    }


def evaluar_posible_socavon(nivel: int, corredor: str, lluvia_activa: bool = False):
    cond = obtener_condiciones_terreno(corredor, lluvia_activa=lluvia_activa)
    info_nivel = NIVELES_VISUALES[nivel]

    puntaje = (
        0.35 * info_nivel["peso_bache"] +
        0.25 * (1.0 if cond["lluvia_frecuente"] else 0.15) +
        0.20 * (1.0 if cond["coladera_cerca"] else 0.10) +
        0.20 * (1.0 if cond["zona_inundable"] else 0.05)
    )

    factores_activos = []
    if nivel >= 4:
        factores_activos.append(f"tamaño del bache ({info_nivel['titulo'].lower()})")
    elif nivel == 3:
        factores_activos.append("bache mediano con filtración")
    if cond["lluvia_frecuente"]:
        factores_activos.append("lluvia en la zona")
    if cond["coladera_cerca"]:
        factores_activos.append("coladera cerca")
    if cond["zona_inundable"]:
        factores_activos.append("zona con encharcamientos")

    se_puede_convertir = puntaje >= 0.45
    aviso = (
        f"Se puede convertir en socavón por {', '.join(factores_activos) if factores_activos else 'humedad en el suelo'}."
        if se_puede_convertir else None
    )

    return {
        "se_puede_convertir": se_puede_convertir,
        "puntaje_riesgo": round(puntaje, 2),
        "aviso": aviso,
        "tipo_terreno": cond["tipo_terreno"],
        "terreno_simple": cond["terreno_simple"],
        "lluvia_frecuente": cond["lluvia_frecuente"],
        "coladera_cerca": cond["coladera_cerca"],
        "zona_inundable": cond["zona_inundable"]
    }


def calcular_cae(costo_inicial: float, tasa_r: float = 0.08, vida_util_n: int = 4) -> float:
    if vida_util_n <= 0:
        return round(costo_inicial, 2)
    denom = 1.0 - ((1.0 + tasa_r) ** (-vida_util_n))
    if denom <= 0:
        return round(costo_inicial, 2)
    return round((costo_inicial * tasa_r) / denom, 2)


def calcular_prioridad_interna(nivel: int, entorno: str, n_rep: int, corredor: str = "", h_m: Optional[float] = None):
    info = NIVELES_VISUALES[nivel]
    cond = obtener_condiciones_terreno(corredor)

    prof_efectiva_m = h_m if (h_m is not None and h_m > 0) else info["h"]
    x_prof = min(1.0, max(0.0, prof_efectiva_m / 0.12))

    pesos_entorno = {
        "escuela_hosp": (0.95, 1.00, 0.90),
        "avenida": (1.00, 0.75, 0.95),
        "colonia": (0.55, 0.50, 0.50)
    }
    x_jer, x_esc, x_trans_ent = pesos_entorno.get(entorno, (0.75, 0.70, 0.70))
    x_trans = round(0.5 * x_trans_ent + 0.5 * cond["transporte_norm"], 3)
    x_corr = min(1.0, math.log(1.0 + max(1, n_rep)) / math.log(16.0))

    score = (
        0.25 * x_prof +
        0.20 * x_jer +
        0.15 * x_esc +
        0.10 * x_trans +
        0.10 * cond["siniestralidad_norm"] +
        0.05 * cond["subsuelo_norm"] +
        0.05 * cond["antiguedad_norm"] +
        0.05 * cond["equidad_norm"] +
        0.05 * x_corr
    )
    return round(min(1.0, max(0.0, score)), 4)


def calcular_material_y_tiempo(L: float, W: float, h: float, dist_km: float = 1.8,
                               vel_kmh: float = 20.0, beta_descanso: float = 0.15):
    P = 2.0 * (L + W)
    A = L * W
    V = L * W * h

    densidad_kg_m3 = 2400.0
    delta_desperdicio = 0.08
    k_esponjamiento = 1.20

    M_kg = densidad_kg_m3 * V * (1.0 + delta_desperdicio)
    V_suelto_m3 = k_esponjamiento * V * (1.0 + delta_desperdicio)

    costo_asfalto_caliente = round(M_kg * 154.0, 2)
    costo_asfalto_frio = round(M_kg * 8.56, 2)
    costo_concreto_hidraulico = round(M_kg * 195.0, 2)
    cae_asfalto_4a = calcular_cae(costo_asfalto_caliente, tasa_r=0.08, vida_util_n=4)
    cae_concreto_15a = calcular_cae(costo_concreto_hidraulico, tasa_r=0.08, vida_util_n=15)

    t_lleg = (dist_km / max(0.1, vel_kmh)) * 60.0
    t_prep = 10.0
    t_corte = P / 0.5
    t_limp = A / 0.25
    t_rell = V / 0.02
    t_comp = (2.0 * A) / 0.20
    t_rep = t_corte + t_limp + t_rell + t_comp
    t_rec = 8.0
    t_trab = t_prep + t_rep + t_rec
    t_desc = beta_descanso * t_trab
    t_total = t_lleg + t_trab + t_desc

    return {
        "largo_cm": round(L * 100.0, 0),
        "ancho_cm": round(W * 100.0, 0),
        "prof_cm": round(h * 100.0, 1),
        "perimetro_m": round(P, 2),
        "area_m2": round(A, 3),
        "volumen_m3": round(V, 4),
        "volumen_suelto_m3": round(V_suelto_m3, 4),
        "asfalto_kg": round(M_kg, 1),
        "costo_asfalto_caliente": costo_asfalto_caliente,
        "costo_asfalto_frio": costo_asfalto_frio,
        "costo_concreto_hidraulico": costo_concreto_hidraulico,
        "cae_asfalto_4a": cae_asfalto_4a,
        "cae_concreto_15a": cae_concreto_15a,
        "tiempo_min": max(1, int(round(t_total, 0)))
    }


def calcular_probabilidad_exito(lluvia_real: bool, prob_lluvia_pct: int, prob_trafico_pct: int,
                                es_avenida: bool = True, p_asistencia: float = 0.90, turno_avanzado: bool = True):
    prob_lluvia_dec = min(0.95, max(0.05, prob_lluvia_pct / 100.0))
    if lluvia_real:
        prob_lluvia_dec = max(prob_lluvia_dec, 0.65)
    p_c = 1.0 - (0.65 * prob_lluvia_dec)

    prob_traf_dec = min(0.95, max(0.10, prob_trafico_pct / 100.0))
    factor_avenida = 1.08 if es_avenida else 0.92
    p_t = max(0.25, min(0.95, 1.0 - (0.65 * prob_traf_dec * factor_avenida)))

    q = 1.0 - p_asistencia
    p_d = (math.comb(4, 3) * (p_asistencia ** 3) * q) + (math.comb(4, 4) * (p_asistencia ** 4))
    p_j = 0.85 if turno_avanzado else 1.00

    p_exito = p_c * p_t * p_d * p_j
    t_efectivo = max(95, math.floor(480 * p_exito))

    riesgos = {
        "Lluvia en la zona": max(0.001, 1.0 - p_c),
        "Tráfico vehicular": max(0.001, 1.0 - p_t),
        "Disponibilidad de personal": max(0.001, 1.0 - p_d),
        "Avance del turno": max(0.001, 1.0 - p_j)
    }
    suma_r = sum(riesgos.values())
    causa_principal = max(riesgos.items(), key=lambda kv: kv[1])
    causa_pct = int(round((causa_principal[1] / suma_r) * 100.0))

    return {
        "p_exito": round(p_exito, 4),
        "viabilidad_pct": int(round(p_exito * 100.0, 0)),
        "tiempo_turno_min": t_efectivo,
        "reprogramar_sugerido": p_exito < 0.45,
        "causa_raiz_principal": f"{causa_principal[0]} ({causa_pct}%)"
    }


def pasa_arbol_decision(bache: dict, tiempo_disponible_min: int, lluvia_real: bool = False) -> bool:
    h_cm = float(bache["logistica"]["prof_cm"])
    t_est = int(bache["logistica"]["tiempo_min"])
    es_zona_critica = (
        bache["entorno"] in ("escuela_hosp", "avenida")
        or obtener_condiciones_terreno(bache["corredor"])["es_avenida"]
    )

    if lluvia_real and h_cm < 4.5 and not es_zona_critica:
        return False

    if h_cm >= 8.0:
        return tiempo_disponible_min >= t_est
    if es_zona_critica:
        return tiempo_disponible_min >= t_est
    if tiempo_disponible_min >= 60 and tiempo_disponible_min >= t_est:
        return True
    return False


def mejorar_ruta_2opt(ruta_pts, base_coord):
    if len(ruta_pts) < 3:
        return ruta_pts

    def costo_secuencia(sec):
        total = 0.0
        prev = base_coord
        for b in sec:
            curr = (b["lat"], b["lon"])
            total += distancia_euclidiana_km(prev, curr)
            prev = curr
        return total

    mejor = ruta_pts[:]
    mejor_costo = costo_secuencia(mejor)
    mejora = True
    while mejora:
        mejora = False
        for i in range(len(mejor) - 1):
            for j in range(i + 1, len(mejor)):
                candidata = mejor[:i] + list(reversed(mejor[i:j + 1])) + mejor[j + 1:]
                c_cand = costo_secuencia(candidata)
                if c_cand + 1e-6 < mejor_costo:
                    mejor = candidata
                    mejor_costo = c_cand
                    mejora = True
    return mejor


def extraer_candidatos_desde_heap():
    heap_copia = max_heap[:]
    ordenados = []
    vistos = set()
    while heap_copia:
        neg_prio, bid = heapq.heappop(heap_copia)
        if bid in vistos or bid not in registro_baches:
            continue
        actual = registro_baches[bid]
        if round(-neg_prio, 4) != round(actual["prioridad"], 4):
            continue
        vistos.add(bid)
        ordenados.append(actual)
    return ordenados


def calcular_capacidad_y_ruta(lluvia_real: bool = False, prob_lluvia_pct: int = 10, prob_trafico_pct: int = 35):
    pendientes_todos = [b for b in extraer_candidatos_desde_heap() if b["estado"] != "Reparado"]
    total_pendientes = len(pendientes_todos)
    avenidas_pend = sum(
        1 for b in pendientes_todos if obtener_condiciones_terreno(b["corredor"])["es_avenida"]
    )
    es_avenida_turno = (avenidas_pend >= max(1, total_pendientes / 2.0))

    prob_info = calcular_probabilidad_exito(
        lluvia_real=lluvia_real,
        prob_lluvia_pct=prob_lluvia_pct,
        prob_trafico_pct=prob_trafico_pct,
        es_avenida=es_avenida_turno
    )
    t_efectivo = prob_info["tiempo_turno_min"]

    candidatos = []
    for b in pendientes_todos:
        if pasa_arbol_decision(b, t_efectivo, lluvia_real=lluvia_real):
            b_copia = dict(b)
            b_copia["riesgo_socavon"] = evaluar_posible_socavon(
                b["nivel"], b["corredor"], lluvia_activa=lluvia_real
            )
            bono_lluvia = 0.25 if (lluvia_real and b_copia["riesgo_socavon"]["se_puede_convertir"]) else 0.0
            b_copia["valor_seleccion"] = round(b["prioridad"] + bono_lluvia, 4)
            candidatos.append(b_copia)

    m = len(candidatos)
    dp = [[0.0] * (t_efectivo + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        ti = max(1, int(candidatos[i - 1]["logistica"]["tiempo_min"]))
        vi = float(candidatos[i - 1]["valor_seleccion"])
        for w in range(t_efectivo + 1):
            if ti <= w:
                dp[i][w] = max(dp[i - 1][w], dp[i - 1][w - ti] + vi)
            else:
                dp[i][w] = dp[i - 1][w]

    elegidos = []
    w = t_efectivo
    for i in range(m, 0, -1):
        if dp[i][w] != dp[i - 1][w]:
            elegidos.append(candidatos[i - 1])
            w -= max(1, int(candidatos[i - 1]["logistica"]["tiempo_min"]))

    pendientes = elegidos[:]
    ruta_inicial = []
    actual = BASE_OPERATIVA
    while pendientes:
        nxt = min(pendientes, key=lambda b: distancia_euclidiana_km(actual, (b["lat"], b["lon"])))
        ruta_inicial.append(nxt)
        actual = (nxt["lat"], nxt["lon"])
        pendientes.remove(nxt)

    ruta = mejorar_ruta_2opt(ruta_inicial, BASE_OPERATIVA)

    vel_tramo = max(11.0, round(24.0 - (prob_trafico_pct / 100.0) * 11.0, 1))
    coord_prev = BASE_OPERATIVA
    for parada in ruta:
        dist_tramo = max(0.3, distancia_euclidiana_km(coord_prev, (parada["lat"], parada["lon"])))
        L_m = parada["logistica"]["largo_cm"] / 100.0
        W_m = parada["logistica"]["ancho_cm"] / 100.0
        h_m = parada["logistica"]["prof_cm"] / 100.0
        parada["logistica"] = calcular_material_y_tiempo(L_m, W_m, h_m, dist_km=dist_tramo, vel_kmh=vel_tramo)
        coord_prev = (parada["lat"], parada["lon"])

    reparados_hoy = sum(1 for b in registro_baches.values() if b["estado"] == "Reparado")
    tiempo_total_ruta = sum(int(b["logistica"]["tiempo_min"]) for b in ruta)
    asfalto_total_kg = round(sum(float(b["logistica"]["asfalto_kg"]) for b in ruta), 1)
    meta_objetivo = max(META_DIARIA_BACHES, reparados_hoy + len(ruta))
    avance_pct = min(100, int(round((reparados_hoy / max(1, meta_objetivo)) * 100)))
    alertas_socavon = sum(1 for b in ruta if b["riesgo_socavon"]["se_puede_convertir"])

    return {
        "viabilidad_pct": prob_info["viabilidad_pct"],
        "reprogramar_sugerido": prob_info["reprogramar_sugerido"],
        "causa_raiz_principal": prob_info["causa_raiz_principal"],
        "tiempo_turno_min": t_efectivo,
        "tiempo_estimado_ruta_min": tiempo_total_ruta,
        "asfalto_total_kg": asfalto_total_kg,
        "reparados_hoy": reparados_hoy,
        "meta_diaria": meta_objetivo,
        "avance_meta_pct": avance_pct,
        "paradas_programadas": len(ruta),
        "alertas_socavon_count": alertas_socavon,
        "ruta_optima": ruta
    }


def guardar_datos_en_disco():
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(list(registro_baches.values()), f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def guardar_reporte(
    bache_id,
    corredor,
    lat,
    lon,
    nivel,
    entorno="avenida",
    L_custom=None,
    W_custom=None,
    h_custom=None,
    n_rep=1,
    estado="Pendiente",
    notas="",
    registrado_por="Ciudadano",
    foto_terminado=None,
    material_usado="Mezcla asfáltica en caliente",
    persistir=True,
    foto_reporte=None,
    actualizar_estado=True,
    fecha_registro=None,
    historial=None
):
    """Registra un bache; conserva el estado existente al vincular duplicados ciudadanos."""
    clave = f"{round(lat, 4)}_{round(lon, 4)}"
    info = NIVELES_VISUALES[nivel]
    L = L_custom if L_custom else info["L"]
    W = W_custom if W_custom else info["W"]
    h = h_custom if h_custom else info["h"]
    dist_inicial = max(0.5, distancia_euclidiana_km(BASE_OPERATIVA, (lat, lon)))
    ahora = datetime.now().isoformat(timespec="minutes")

    if clave in rejilla_hash:
        existente = registro_baches[rejilla_hash[clave]]
        existente["n_reportes"] = int(existente.get("n_reportes", 1)) + 1
        existente["nivel"] = max(int(existente.get("nivel", nivel)), nivel)
        estado_anterior = existente.get("estado", "Pendiente")
        if estado and actualizar_estado and estado != estado_anterior:
            existente["estado"] = estado
            existente.setdefault("historial", []).append({
                "fecha": ahora,
                "estado": estado,
                "detalle": f"Estado actualizado de {estado_anterior} a {estado}."
            })
        if notas:
            existente["notas"] = notas
        if registrado_por and registrado_por != "Ciudadano":
            existente["registrado_por"] = registrado_por
        if foto_terminado:
            existente["foto_terminado"] = foto_terminado
        if foto_reporte:
            existente["foto_reporte"] = foto_reporte
        if material_usado:
            existente["material_usado"] = material_usado
        if L_custom and W_custom and h_custom:
            existente["logistica"] = calcular_material_y_tiempo(
                L_custom, W_custom, h_custom, dist_km=dist_inicial
            )
        existente["prioridad"] = calcular_prioridad_interna(
            existente["nivel"],
            existente.get("entorno", entorno),
            existente["n_reportes"],
            corredor=existente["corredor"],
            h_m=existente["logistica"]["prof_cm"] / 100.0
        )
        existente["nivel_info"] = NIVELES_VISUALES[existente["nivel"]]
        existente["riesgo_socavon"] = evaluar_posible_socavon(
            existente["nivel"], existente["corredor"]
        )
        existente.setdefault("historial", []).append({
            "fecha": ahora,
            "estado": existente.get("estado", "Pendiente"),
            "detalle": "Se vinculó un reporte adicional a esta incidencia existente."
        })
        existente["fecha_actualizacion"] = ahora
        heapq.heappush(max_heap, (-existente["prioridad"], existente["id"]))
        if persistir:
            guardar_datos_en_disco()
        return existente, True

    prio = calcular_prioridad_interna(nivel, entorno, n_rep, corredor=corredor, h_m=h)
    logistica = calcular_material_y_tiempo(L, W, h, dist_km=dist_inicial)
    riesgo_soc = evaluar_posible_socavon(nivel, corredor)
    fecha_final = fecha_registro or (ahora if persistir else None)
    historial_final = list(historial or [])
    if not historial_final and fecha_final:
        historial_final.append({
            "fecha": fecha_final,
            "estado": estado,
            "detalle": "Reporte registrado en el sistema."
        })

    item = {
        "id": bache_id,
        "corredor": corredor,
        "lat": lat,
        "lon": lon,
        "nivel": nivel,
        "nivel_info": info,
        "entorno": entorno,
        "n_reportes": n_rep,
        "prioridad": prio,
        "logistica": logistica,
        "riesgo_socavon": riesgo_soc,
        "estado": estado,
        "notas": notas or "Reporte ciudadano",
        "registrado_por": registrado_por,
        "foto_terminado": foto_terminado,
        "foto_reporte": foto_reporte,
        "material_usado": material_usado or "Mezcla asfáltica en caliente",
        "fecha_registro": fecha_final,
        "fecha_actualizacion": ahora if persistir else fecha_final,
        "historial": historial_final
    }
    rejilla_hash[clave] = bache_id
    registro_baches[bache_id] = item
    heapq.heappush(max_heap, (-prio, bache_id))
    if persistir:
        guardar_datos_en_disco()
    return item, False


def inicializar_datos():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                cargados = json.load(f)
            if isinstance(cargados, list) and len(cargados) > 0:
                for b in cargados:
                    logi = b.get("logistica", {})
                    guardar_reporte(
                        b["id"], b["corredor"], float(b["lat"]), float(b["lon"]),
                        int(b["nivel"]), b.get("entorno", "avenida"),
                        L_custom=float(logi.get("largo_cm", 96)) / 100.0,
                        W_custom=float(logi.get("ancho_cm", 71)) / 100.0,
                        h_custom=float(logi.get("prof_cm", 6.4)) / 100.0,
                        n_rep=int(b.get("n_reportes", 1)),
                        estado=b.get("estado", "Pendiente"),
                        notas=b.get("notas", ""),
                        registrado_por=b.get("registrado_por", "Sistema"),
                        foto_terminado=b.get("foto_terminado"),
                        persistir=False,
                        foto_reporte=b.get("foto_reporte"),
                        fecha_registro=b.get("fecha_registro"),
                        historial=b.get("historial", [])
                    )
                return
        except Exception:
            pass

    for r in REPORTES_INICIALES:
        guardar_reporte(
            r["id"], r["corredor"], r["lat"], r["lon"], r["nivel"], r["entorno"],
            r["L_real"], r["W_real"], r["h_real"], r["n_reportes"], r["estado"],
            r["notas"], r["registrado_por"], r.get("foto_terminado"), persistir=False
        )
    guardar_datos_en_disco()



# Parámetros actuariales tomados del dictamen técnico NIF C-9 proporcionado.
# Son supuestos académicos de estimación; requieren validación contable y documental.
PARAMETROS_ACTUARIALES = {
    "chico": {"etiqueta": "Chico", "volumen_max": 0.02, "p_rezago": 0.500, "p_siniestro": 0.15, "p_reclamo": 0.25, "costo_indemnizacion": 6500.00},
    "mediano": {"etiqueta": "Mediano", "volumen_max": 0.07, "p_rezago": 0.329, "p_siniestro": 0.55, "p_reclamo": 0.40, "costo_indemnizacion": 12500.00},
    "grande": {"etiqueta": "Grande", "volumen_max": None, "p_rezago": 0.781, "p_siniestro": 0.85, "p_reclamo": 0.60, "costo_indemnizacion": 22000.00}
}

REFERENCIA_DICTAMEN_NIF_C9 = {
    "baches_activos": 289,
    "siniestros_esperados": 34.03,
    "provision_mxn": 632690.31,
    "concentracion_grandes_pct": 80.3,
    "baches_grandes": 58,
    "provision_grandes_mxn": 508243.56,
    "escenario_740": {"baches": 740, "siniestros_esperados": 87.13, "provision_mxn": 1620037.47}
}


def clasificar_severidad_actuarial(volumen_m3: float) -> str:
    if volumen_m3 < 0.02:
        return "chico"
    if volumen_m3 <= 0.07:
        return "mediano"
    return "grande"


def calcular_resumen_actuarial():
    """Calcula una estimación dinámica usando los baches activos del sistema."""
    activos = [
        b for b in registro_baches.values()
        if str(b.get("estado", "")).strip().lower() not in {"reparado", "cerrado", "cancelado"}
    ]
    grupos = {k: [] for k in PARAMETROS_ACTUARIALES}
    costo_preventivo_total = 0.0

    for bache in activos:
        logistica = bache.get("logistica", {})
        volumen = float(logistica.get("volumen_m3", 0.0) or 0.0)
        if volumen <= 0:
            volumen = (
                float(logistica.get("largo_cm", 0.0)) / 100.0
                * float(logistica.get("ancho_cm", 0.0)) / 100.0
                * float(logistica.get("prof_cm", 0.0)) / 100.0
            )
        categoria = clasificar_severidad_actuarial(volumen)
        grupos[categoria].append(bache)
        costo_preventivo_total += float(logistica.get("costo_asfalto_frio", 0.0) or 0.0)

    detalle = []
    provisiones_totales = 0.0
    siniestros_totales = 0.0
    for categoria, parametros in PARAMETROS_ACTUARIALES.items():
        registros = grupos[categoria]
        cantidad = len(registros)
        probabilidad = parametros["p_rezago"] * parametros["p_siniestro"] * parametros["p_reclamo"]
        siniestros = cantidad * probabilidad
        provision = siniestros * parametros["costo_indemnizacion"]
        provisiones_totales += provision
        siniestros_totales += siniestros
        profundidades = [float(x.get("logistica", {}).get("prof_cm", 0.0) or 0.0) for x in registros]
        detalle.append({
            "categoria": categoria,
            "etiqueta": parametros["etiqueta"],
            "cantidad": cantidad,
            "porcentaje": round((cantidad / max(1, len(activos))) * 100.0, 1),
            "p_rezago": parametros["p_rezago"],
            "p_siniestro": parametros["p_siniestro"],
            "p_reclamo": parametros["p_reclamo"],
            "probabilidad_conjunta": round(probabilidad, 6),
            "siniestros_esperados": round(siniestros, 2),
            "costo_indemnizacion": parametros["costo_indemnizacion"],
            "provision_mxn": round(provision, 2),
            "profundidad_media_cm": round(sum(profundidades) / len(profundidades), 2) if profundidades else 0.0
        })

    categoria_grande = next(x for x in detalle if x["categoria"] == "grande")
    return {
        "ok": True,
        "metodo": "Valor esperado por estratos de severidad",
        "base": "Baches activos registrados en Vialidad Carranza",
        "total_activos": len(activos),
        "total_reparados": sum(1 for b in registro_baches.values() if str(b.get("estado", "")).lower() == "reparado"),
        "siniestros_esperados": round(siniestros_totales, 2),
        "provision_estimada_mxn": round(provisiones_totales, 2),
        "costo_preventivo_referencia_app_mxn": round(costo_preventivo_total, 2),
        "provision_grandes_mxn": categoria_grande["provision_mxn"],
        "participacion_grandes_pct": round((categoria_grande["provision_mxn"] / provisiones_totales) * 100.0, 1) if provisiones_totales else 0.0,
        "categorias": detalle,
        "parametros": "Supuestos del dictamen proporcionado; la probabilidad de rezago se aplica por estrato.",
        "referencia_dictamen": REFERENCIA_DICTAMEN_NIF_C9
    }

inicializar_datos()
inicializar_bitacora_trabajadores()


@app.get("/", response_class=HTMLResponse)
def inicio():
    with open(os.path.join(STATIC_DIR, "index.html"), "r", encoding="utf-8") as f:
        return f.read()


@app.get("/api/panel")
def panel_datos(lluvia_real: bool = False, prob_lluvia: int = 10, prob_trafico: int = 35):
    plan = calcular_capacidad_y_ruta(
        lluvia_real=lluvia_real,
        prob_lluvia_pct=prob_lluvia,
        prob_trafico_pct=prob_trafico
    )
    lista_ordenada = []
    for b in sorted(registro_baches.values(), key=lambda x: x["prioridad"], reverse=True):
        b_item = dict(b)
        b_item["riesgo_socavon"] = evaluar_posible_socavon(b["nivel"], b["corredor"], lluvia_activa=lluvia_real)
        lista_ordenada.append(b_item)
    hoy = fecha_hoy_str()
    asistencia_hoy = [a for a in bitacora_trabajadores if a.get("fecha") == hoy]
    return {
        "plan": plan,
        "baches": lista_ordenada,
        "asistencia_hoy": asistencia_hoy,
        "fecha_hoy": hoy
    }


@app.get("/api/riesgo-financiero")
def riesgo_financiero():
    return calcular_resumen_actuarial()


@app.get("/api/reporte/{folio}")
def consultar_reporte(folio: str):
    """Devuelve únicamente datos públicos para seguimiento ciudadano."""
    bache = registro_baches.get(folio.strip().upper())
    if not bache:
        return {"ok": False, "mensaje": "No encontramos ese folio. Revisa que esté escrito correctamente."}

    historial = bache.get("historial") or [{
        "fecha": "Fecha histórica no disponible",
        "estado": bache.get("estado", "Pendiente"),
        "detalle": "Este registro se incorporó antes de activar el historial detallado."
    }]
    return {
        "ok": True,
        "folio": bache.get("id"),
        "calle": bache.get("corredor"),
        "estado": bache.get("estado", "Pendiente"),
        "nivel": bache.get("nivel_info", {}).get("titulo", "Bache reportado"),
        "prioridad": bache.get("prioridad", 0),
        "fecha_registro": bache.get("fecha_registro"),
        "fecha_actualizacion": bache.get("fecha_actualizacion"),
        "foto_reporte": bache.get("foto_reporte"),
        "foto_terminado": bache.get("foto_terminado"),
        "historial": historial
    }


@app.post("/api/login-trabajador")
def login_trabajador(
    nombre_trabajador: str = Form(...),
    password_trabajador: str = Form(...),
    turno_trabajador: str = Form(""),
    cuadrilla_trabajador: str = Form("")
):
    usuario_clave = nombre_trabajador.strip().lower()
    if usuario_clave in CREDENCIALES_TRABAJADORES and CREDENCIALES_TRABAJADORES[usuario_clave]["pass"] == password_trabajador.strip():
        registro_turno = registrar_entrada_trabajador(
            nombre_trabajador,
            turno_elegido=turno_trabajador,
            cuadrilla_elegida=cuadrilla_trabajador
        )
        return {
            "ok": True,
            "trabajador": nombre_trabajador.strip(),
            "registro_turno": registro_turno
        }
    return {"ok": False, "mensaje": "Nombre de trabajador o contraseña incorrectos."}


@app.post("/reportar-ciudadano", response_class=HTMLResponse)
def reportar_ciudadano(
    latitud: float = Form(...),
    longitud: float = Form(...),
    nivel_bache: int = Form(...),
    corredor: str = Form("Calle de Venustiano Carranza"),
    entorno: str = Form("avenida"),
    notas: str = Form(""),
    foto_reporte: Optional[UploadFile] = File(None)
):
    if nivel_bache not in NIVELES_VISUALES:
        return HTMLResponse("Nivel de bache no válido.", status_code=400)
    if not (19.35 <= latitud <= 19.50 and -99.20 <= longitud <= -99.03):
        return HTMLResponse("La ubicación debe estar dentro de la zona de Venustiano Carranza.", status_code=400)

    url_foto_reporte = None
    if foto_reporte and foto_reporte.filename:
        ext = os.path.splitext(foto_reporte.filename)[1].lower()
        permitidas = {".jpg", ".jpeg", ".png", ".webp"}
        if ext not in permitidas:
            return HTMLResponse("La fotografía debe ser JPG, PNG o WEBP.", status_code=400)
        contenido = foto_reporte.file.read(8 * 1024 * 1024 + 1)
        if len(contenido) > 8 * 1024 * 1024:
            return HTMLResponse("La fotografía supera el límite de 8 MB.", status_code=400)
        nombre_archivo = f"reporte_{uuid.uuid4().hex[:12]}{ext}"
        ruta_destino = os.path.join(EVIDENCIAS_DIR, nombre_archivo)
        with open(ruta_destino, "wb") as archivo:
            archivo.write(contenido)
        url_foto_reporte = f"/static/evidencias/{nombre_archivo}"

    nuevo_id = f"VC-{101 + len(registro_baches)}"
    bache, duplicado = guardar_reporte(
        nuevo_id,
        corredor,
        latitud,
        longitud,
        nivel_bache,
        entorno,
        notas=notas.strip(),
        registrado_por="Ciudadano",
        foto_reporte=url_foto_reporte,
        actualizar_estado=False
    )
    mensaje = (
        "Tu aviso se vinculó con una incidencia que ya estaba registrada. El estado de atención se conservó."
        if duplicado
        else "Tu reporte quedó registrado. Guarda el folio para consultar los avances."
    )
    folio_html = escape(str(bache["id"]))
    calle_html = escape(str(bache["corredor"]))
    nivel_html = escape(str(bache["nivel_info"]["titulo"]))
    mensaje_html = escape(mensaje)
    return f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
      <meta charset="UTF-8">
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <title>Reporte enviado | Vialidad Carranza</title>
      <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&family=Space+Grotesk:wght@700&display=swap" rel="stylesheet">
      <style>
        body {{ font-family: Inter, sans-serif; background:#0B121C; color:#F1F5F9; display:flex; align-items:center; justify-content:center; min-height:100vh; margin:0; padding:1rem; }}
        .card {{ background:#182334; max-width:500px; width:100%; border-radius:20px; padding:2.2rem; text-align:center; border:1px solid rgba(241,245,249,.12); border-top:6px solid #F59E0B; box-shadow:0 24px 50px rgba(0,0,0,.4); }}
        .folio {{ display:inline-block; background:#0B121C; color:#F59E0B; border:1px solid rgba(245,158,11,.4); font-weight:800; padding:.4rem 1rem; border-radius:999px; margin-bottom:1rem; }}
        h1 {{ font-family:'Space Grotesk',sans-serif; font-size:1.65rem; margin:.2rem 0 .7rem; }}
        p {{ color:#CBD5E1; line-height:1.6; }}
        .resumen {{ background:#111927; border:1px solid rgba(241,245,249,.1); border-radius:12px; padding:1rem; margin:1.2rem 0; text-align:left; line-height:1.8; }}
        .btn {{ display:block; background:#F59E0B; color:#0B121C; font-weight:800; text-decoration:none; padding:.9rem; border-radius:11px; margin-top:.8rem; }}
        .secondary {{ background:transparent; color:#F1F5F9; border:1px solid #64748B; }}
      </style>
    </head>
    <body><main class="card">
      <span class="folio">Folio {folio_html}</span>
      <h1>¡Gracias por ayudar a cuidar las calles!</h1>
      <p>{mensaje_html}</p>
      <div class="resumen"><div><strong>Calle:</strong> {calle_html}</div><div><strong>Clasificación:</strong> {nivel_html}</div><div><strong>Estado actual:</strong> {escape(str(bache.get('estado', 'Pendiente')))}</div></div>
      <a href="/#sec-seguimiento" class="btn">Consultar el avance de mi folio</a>
      <a href="/" class="btn secondary">Volver a Vialidad Carranza</a>
    </main></body></html>
    """


@app.post("/brigada/registrar-bache", response_class=HTMLResponse)
async def brigada_registrar_bache(
    trabajador_autorizado: str = Form(...),
    password_autorizada: str = Form(...),
    corredor: str = Form(...),
    latitud: float = Form(...),
    longitud: float = Form(...),
    nivel_bache: int = Form(...),
    largo_cm: float = Form(...),
    ancho_cm: float = Form(...),
    profundidad_cm: float = Form(...),
    estado: str = Form("En Ruta"),
    material_usado: str = Form("Mezcla asfáltica en caliente"),
    notas: str = Form("Medición completa en campo"),
    foto_evidencia: Optional[UploadFile] = File(None)
):
    usuario_clave = trabajador_autorizado.strip().lower()
    if usuario_clave not in CREDENCIALES_TRABAJADORES or CREDENCIALES_TRABAJADORES[usuario_clave]["pass"] != password_autorizada.strip():
        return RedirectResponse(url="/#trabajadores", status_code=303)

    url_foto_guardada = None
    if foto_evidencia and foto_evidencia.filename:
        ext = os.path.splitext(foto_evidencia.filename)[1].lower()
        if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
            ext = ".jpg"
        nombre_archivo = f"evidencia_{uuid.uuid4().hex[:10]}{ext}"
        ruta_destino = os.path.join(EVIDENCIAS_DIR, nombre_archivo)
        with open(ruta_destino, "wb") as buffer:
            shutil.copyfileobj(foto_evidencia.file, buffer)
        url_foto_guardada = f"/static/evidencias/{nombre_archivo}"

    nuevo_id = f"VC-{101 + len(registro_baches)}"
    guardar_reporte(
        nuevo_id, corredor, latitud, longitud, nivel_bache, "avenida",
        L_custom=largo_cm / 100.0,
        W_custom=ancho_cm / 100.0,
        h_custom=profundidad_cm / 100.0,
        estado=estado,
        notas=notas,
        registrado_por=trabajador_autorizado.strip(),
        foto_terminado=url_foto_guardada,
        material_usado=material_usado.strip() or "Mezcla asfáltica en caliente"
    )

    hoy = fecha_hoy_str()
    for reg in bitacora_trabajadores:
        if reg["fecha"] == hoy and reg["usuario"].lower() == usuario_clave:
            reg["baches_atendidos"] = int(reg.get("baches_atendidos", 0)) + 1
            guardar_asistencia_en_disco()
            break

    return RedirectResponse(url="/#trabajadores", status_code=303)
