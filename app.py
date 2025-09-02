# -*- coding: utf-8 -*-


import tkinter as tk
from tkinter import ttk, messagebox
from decimal import Decimal, InvalidOperation

# Motor CLIPS
try:
    import clips
except ImportError:
    raise SystemExit(
        "No se encontró 'clipspy'. Instala con:  pip install clipspy  y vuelve a ejecutar."
    )

# -----------------------------
# Utilidades de categorización
# -----------------------------
def categorizar_temperatura(temp_c: float) -> str:
    """
    Devuelve categoría de fiebre en español:
    - normal: < 37.5
    - febricula: 37.5–38.0
    - moderada: 38.0–39.0
    - alta: >= 39.0
    - hipertermia_critica: >= 40.0 (alerta)
    """
    if temp_c >= 40.0:
        return "hipertermia_critica"
    if temp_c >= 39.0:
        return "alta"
    if temp_c >= 38.0:
        return "moderada"
    if temp_c >= 37.5:
        return "febricula"
    return "normal"


# --------------------------------
# Conocimiento (hechos y reglas)
# --------------------------------
def construir_conocimiento(env: clips.Environment):
    """
    Define templates y reglas en el entorno CLIPS.
    Las reglas usan hechos simples del tipo (sintoma X), (paciente (edad N) (temp-cat X) (duracion_dias N)),
    y generan (diagnostico ...) y (recomendacion ...).
    """
    # Plantillas
    env.build("(deftemplate paciente (slot edad (type INTEGER)) (slot temp-cat (type SYMBOL)) (slot duracion_dias (type INTEGER)))")
    env.build("(deftemplate diagnostico (slot condicion (type STRING)) (slot confianza (type FLOAT)) (slot explicacion (type STRING)))")
    env.build("(deftemplate recomendacion (slot texto (type STRING)))")
    env.build("(deftemplate alerta (slot nivel (type SYMBOL)) (slot texto (type STRING)))")
    # Síntomas se asertan como hechos atómicos: (sintoma dolor_cabeza), (sintoma tos_seca), etc.

    # -------------- Reglas de severidad/alerta --------------
    env.build(r"""
    (defrule alerta-hipertermia
        (paciente (temp-cat hipertermia_critica))
        =>
        (assert (alerta (nivel alto) (texto "Temperatura ≥ 40°C. Buscar atención de urgencia.")))
        (assert (recomendacion (texto "Hidratación inmediata y evaluación médica urgente."))))
    """)

    env.build(r"""
    (defrule alerta-respiratoria
        (or (sintoma dificultad_respirar) (sintoma dolor_pecho) (sintoma confusion))
        =>
        (assert (alerta (nivel alto) (texto "Síntoma de alarma (respiración/pecho/confusión). Acude a urgencias."))))
    """)

    env.build(r"""
    (defrule alerta-rash-fiebre-alta
        (paciente (temp-cat alta|hipertermia_critica))
        (sintoma sarpullido)
        =>
        (assert (alerta (nivel medio) (texto "Fiebre alta + sarpullido. Requiere valoración médica pronta."))))
    """)

    # -------------- Reglas diagnósticas (orientativas) --------------

    # Resfriado común
    env.build(r"""
    (defrule dx-resfriado
        (or (paciente (temp-cat normal)) (paciente (temp-cat febricula)))
        (sintoma congestion_nasal)
        (sintoma estornudos)
        (sintoma dolor_garganta)
        =>
        (assert (diagnostico
            (condicion "Resfriado común")
            (confianza 0.7)
            (explicacion "Congestión + estornudos + odinofagia con fiebre baja o ausente.")))
        (assert (recomendacion (texto "Reposo, líquidos, analgésico si hay malestar."))))
    """)

    # Gripe (influenza)
    env.build(r"""
    (defrule dx-gripe
        (or (paciente (temp-cat moderada)) (paciente (temp-cat alta)))
        (sintoma dolor_muscular)
        (sintoma fatiga)
        (sintoma tos_seca)
        =>
        (assert (diagnostico
            (condicion "Gripe (influenza)")
            (confianza 0.75)
            (explicacion "Fiebre moderada/alta + mialgias + fatiga + tos seca.")))
        (assert (recomendacion (texto "Hidratación, reposo; considerar evaluación si riesgo/embarazo/ancianidad."))))
    """)

    # Migraña
    env.build(r"""
    (defrule dx-migrana
        (not (paciente (temp-cat moderada|alta|hipertermia_critica)))
        (sintoma dolor_cabeza)
        (sintoma nauseas)
        (sintoma fotofobia)
        =>
        (assert (diagnostico
            (condicion "Migraña")
            (confianza 0.65)
            (explicacion "Cefalea + náuseas + fotofobia sin fiebre significativa.")))
        (assert (recomendacion (texto "Ambiente oscuro/silencioso; analgésico si procede; valorar factores desencadenantes."))))
    """)

    # Faringitis estreptocócica (orientativa)
    env.build(r"""
    (defrule dx-faringitis-estreptococica
        (paciente (temp-cat moderada|alta|febricula))
        (sintoma dolor_garganta)
        (not (sintoma tos_seca))
        (not (sintoma tos_productiva))
        =>
        (assert (diagnostico
            (condicion "Faringitis (posible estreptocócica)")
            (confianza 0.6)
            (explicacion "Dolor de garganta con fiebre y sin tos sugiere etiología bacteriana.")))
        (assert (recomendacion (texto "Consultar para prueba rápida estreptococo / cultivo."))))
    """)

    # Deshidratación (orientativa)
    env.build(r"""
    (defrule dx-deshidratacion
        (or (sintoma vomitos) (sintoma diarrea))
        (or (sintoma sed_intensa) (sintoma mareo))
        =>
        (assert (diagnostico
            (condicion "Deshidratación (riesgo)")
            (confianza 0.7)
            (explicacion "Pérdidas gastrointestinales + sed/mareo.")))
        (assert (recomendacion (texto "Sales de rehidratación oral; consultar si vómito persistente."))))
    """)

    # Sospecha COVID-19
    env.build(r"""
    (defrule dx-covid-sospecha
        (or (paciente (temp-cat febricula)) (paciente (temp-cat moderada)) (paciente (temp-cat alta)))
        (sintoma tos_seca)
        (sintoma anosmia_hiposmia)
        =>
        (assert (diagnostico
            (condicion "Sospecha de COVID-19")
            (confianza 0.7)
            (explicacion "Fiebre/t° elevada + tos seca + alteración del olfato/sabor.")))
        (assert (recomendacion (texto "Realizar prueba diagnóstica y aislamiento según normativa local."))))
    """)

    # -------------- Reglas de duración (complicación / seguimiento) --------------
    env.build(r"""
    (defrule duracion-prolongada
        (paciente (duracion_dias ?d&:(>= ?d 7)))
        =>
        (assert (recomendacion (texto "Síntomas ≥ 7 días: considerar evaluación médica."))))
    """)

    # -------------- Reglas "explicativas"/genéricas --------------
    env.build(r"""
    (defrule fiebre-hidratacion
        (or (paciente (temp-cat febricula)) (paciente (temp-cat moderada)) (paciente (temp-cat alta)))
        =>
        (assert (recomendacion (texto "Control de temperatura cada 6–8 h e hidratación suficiente."))))
    """)


# --------------------------------
# Motor de inferencia (una corrida)
# --------------------------------
def ejecutar_inferencia(edad: int, temp_c: float, duracion: int, sintomas_seleccionados: list[str]):
    env = clips.Environment()
    construir_conocimiento(env)

    # Hechos del paciente
    temp_cat = categorizar_temperatura(temp_c)
    env.assert_string(f'(paciente (edad {edad}) (temp-cat {temp_cat}) (duracion_dias {duracion}))')

    # Hechos de síntomas, p. ej. (sintoma dolor_cabeza)
    for s in sintomas_seleccionados:
        env.assert_string(f'(sintoma {s})')

    # Ejecutar
    env.run()

    # Recoger resultados
    diagnosticos = []
    recomendaciones = []
    alertas = []

    for fact in env.facts():
        t = fact.template.name
        if t == "diagnostico":
            diagnosticos.append({
                "condicion": fact["condicion"],
                "confianza": float(fact["confianza"]),
                "explicacion": fact["explicacion"],
            })
        elif t == "recomendacion":
            recomendaciones.append(str(fact["texto"]))
        elif t == "alerta":
            alertas.append({
                "nivel": fact["nivel"],
                "texto": fact["texto"],
            })

    # Ordenar diagnósticos por confianza desc
    diagnosticos.sort(key=lambda d: d["confianza"], reverse=True)

    return {
        "temp_cat": temp_cat,
        "diagnosticos": diagnosticos,
        "recomendaciones": list(dict.fromkeys(recomendaciones)),  # sin duplicados
        "alertas": alertas,
    }


# -----------------------
# Interfaz (Tkinter)
# -----------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Sistema Experto de Diagnóstico De Enfermedades")
        self.geometry("900x640")

        # ----------- Entradas principales -----------
        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="x")

        # En __init__ (arriba con las otras variables)
        self.nombre_var = tk.StringVar(value="")
        # En __init__, después de crear 'frm' y ANTES de los campos o justo después (no importa el orden):
        ttk.Label(frm, text="Nombre:").grid(row=1, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.nombre_var, width=22).grid(row=1, column=1, sticky="w", padx=(0, 15))


        ttk.Label(frm, text="Edad (años):").grid(row=0, column=0, sticky="w")
        self.edad_var = tk.StringVar(value="")
        ttk.Entry(frm, textvariable=self.edad_var, width=10).grid(row=0, column=1, sticky="w", padx=(0, 15))

        ttk.Label(frm, text="Temperatura (°C):").grid(row=0, column=2, sticky="w")
        self.temp_var = tk.StringVar(value="")
        ttk.Entry(frm, textvariable=self.temp_var, width=10).grid(row=0, column=3, sticky="w", padx=(0, 15))

        ttk.Label(frm, text="Duración de síntomas (días):").grid(row=0, column=4, sticky="w")
        self.duracion_var = tk.StringVar(value="")
        ttk.Entry(frm, textvariable=self.duracion_var, width=10).grid(row=0, column=5, sticky="w", padx=(0, 15))

        # ----------- Lista de síntomas -----------
        sintomas = [
            ("Fiebre/Calor", "fiebre"),  # no usado en reglas; ilustrativo
            ("Dolor de cabeza", "dolor_cabeza"),
            ("Tos seca", "tos_seca"),
            ("Tos productiva", "tos_productiva"),
            ("Dolor de garganta", "dolor_garganta"),
            ("Congestión nasal", "congestion_nasal"),
            ("Estornudos", "estornudos"),
            ("Dolor muscular", "dolor_muscular"),
            ("Fatiga", "fatiga"),
            ("Náuseas", "nauseas"),
            ("Vómitos", "vomitos"),
            ("Diarrea", "diarrea"),
            ("Pérdida/alteración del olfato/sabor", "anosmia_hiposmia"),
            ("Sarpullido", "sarpullido"),
            ("Fotofobia (molestia a la luz)", "fotofobia"),
            ("Mareo/Aturdimiento", "mareo"),
            ("Sed intensa/Boca seca", "sed_intensa"),
            ("Dificultad para respirar", "dificultad_respirar"),
            ("Dolor en el pecho", "dolor_pecho"),
            ("Confusión/Desorientación", "confusion"),
        ]
        self.sintomas_map = {}
        box = ttk.LabelFrame(self, text="Selecciona tus síntomas presentes hasta ahora")
        box.pack(fill="x", padx=12, pady=6)

        # Distribuir en columnas
        cols = 3
        for i, (label, key) in enumerate(sintomas):
            var = tk.BooleanVar(value=False)
            self.sintomas_map[key] = var
            r, c = divmod(i, (len(sintomas) + cols - 1)//cols) if False else (i // (len(sintomas)//cols + 1), i % (len(sintomas)//cols + 1))
        # Para evitar cálculos raros de columnas, simplemente ponemos en 3 columnas manual
        for i, (label, key) in enumerate(sintomas):
            var = self.sintomas_map[key]
            col = i // 7  # 3 columnas ~7 ítems c/u
            row = i % 7
            ttk.Checkbutton(box, text=label, variable=var).grid(row=row, column=col, sticky="w", padx=8, pady=2)

        # ----------- Botón ejecutar -----------
        btn = ttk.Button(self, text="Diagnosticar", command=self._diagnosticar)
        btn.pack(pady=8)

        # ----------- Salida -----------
        self.out = tk.Text(self, height=18, wrap="word")
        self.out.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.out.configure(state="disabled")

        

    def _diagnosticar(self):
        # Validaciones
        nombre = self.nombre_var.get().strip()
        if not nombre:
            messagebox.showerror("Error", "Ingresa el nombre del paciente.")
            return
        
        try:
            edad = int(self.edad_var.get())
            if edad < 0 or edad > 120:
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Edad inválida.")
            return

        try:
            temp_c = float(Decimal(self.temp_var.get().replace(",", ".")))
            if temp_c < 30.0 or temp_c > 45.0:
                raise ValueError
        except (InvalidOperation, ValueError):
            messagebox.showerror("Error", "Temperatura inválida (usa °C, p. ej. 37.8).")
            return

        try:
            duracion = int(self.duracion_var.get())
            if duracion < 0 or duracion > 60:
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Duración inválida (0–60 días).")
            return

        sintomas_sel = [k for k, v in self.sintomas_map.items() if v.get()]

        # Ejecutar motor
        resultado = ejecutar_inferencia(edad, temp_c, duracion, sintomas_sel)

        # Mostrar
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")

        self.out.insert("end", f"Paciente: {nombre} — Edad: {edad} años\n")
        self.out.insert("end", f"Temperatura: {temp_c:.1f} °C → categoría: {resultado['temp_cat']}\n")
        self.out.insert("end", f"Duración: {duracion} días\n\n")

        if resultado["alertas"]:
            self.out.insert("end", "⚠️  ALERTAS:\n")
            for a in resultado["alertas"]:
                self.out.insert("end", f"  - [{a['nivel']}] {a['texto']}\n")
            self.out.insert("end", "\n")

        if resultado["diagnosticos"]:
            self.out.insert("end", "Posibles condiciones (confiabilidad):\n")
            for d in resultado["diagnosticos"]:
                conf = int(round(d["confianza"] * 100))
                self.out.insert("end", f"  • {d['condicion']} — {conf}%\n")
                self.out.insert("end", f"    ↳ {d['explicacion']}\n")
            self.out.insert("end", "\n")
        else:
            self.out.insert("end", "No se encontró un diagnóstico orientativo con los sintomas actuales.\n\n")

        if resultado["recomendaciones"]:
            self.out.insert("end", "Recomendaciones/seguimiento:\n")
            for r in resultado["recomendaciones"]:
                self.out.insert("end", f"  - {r}\n")

        self.out.insert("end", "\n")
        self.out.configure(state="disabled")


if __name__ == "__main__":
    app = App()
    app.mainloop()
