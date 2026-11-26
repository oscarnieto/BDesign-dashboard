"""Convierte la pestaña "2026 total" de Google Sheets en datos.xlsx.

Uso:
    python3 tools/gsheet_a_datos.py valores.json plantilla.xlsx salida.xlsx

- valores.json: los valores de la pestaña tal cual los devuelve Google Sheets
  (lista de filas). La pestaña tiene un bloque por tabla dinámica: título,
  cabecera con los meses ("enero 2026"…) y filas hasta "Suma total".
- plantilla.xlsx: el datos.xlsx publicado. Se reutilizan sus formatos y la
  hoja de Instrucciones; los datos se reescriben enteros.

Después hay que recalcular las fórmulas (LibreOffice) para que el archivo
guarde los valores que lee el dashboard.
"""
import json
import sys
from copy import copy

import openpyxl
from openpyxl.utils import get_column_letter as L

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
         "Septiembre", "Octubre", "Noviembre", "Diciembre"]


def mes(celda):
    s = str(celda).strip().lower()
    return next((i for i, m in enumerate(MESES) if s.startswith(m[:3].lower())), -1)


def numero(v):
    s = str(v).strip()
    if not s:
        return None
    return float(s.replace(".", "").replace(",", ".")) if "," in s else float(s)


# ── Lectura de la pestaña de Google Sheets ─────────────
def bloque(filas, i_cabecera):
    """Filas de datos bajo la cabecera i_cabecera: [(nombre, {mes: valor})]."""
    cab = filas[i_cabecera]
    cols = {c: mes(h) for c, h in enumerate(cab) if c > 0 and mes(h) >= 0}
    datos = []
    for fila in filas[i_cabecera + 1:]:
        if not fila:
            break
        nombre = str(fila[0]).strip()
        if nombre.lower() == "suma total":
            break
        if not nombre:
            continue  # fila "(en blanco)" de la tabla dinámica
        vals = {m: numero(fila[c]) for c, m in cols.items() if c < len(fila) and numero(fila[c]) is not None}
        datos.append((nombre, vals))
    return datos, max(cols.values())


def leer_gsheet(filas):
    def tras_titulo(titulo):
        i = next(k for k, f in enumerate(filas) if f and str(f[0]).strip().lower() == titulo.lower())
        return bloque(filas, i + 1)

    t = {
        "Tipologia": tras_titulo("Volumen por tipología"),
        "Negocio_Volumen": tras_titulo("Volumen por departamento"),
        "Negocio_Horas": tras_titulo("Horas por negocio"),
        "Ciudad": tras_titulo("Volumen por ciudad"),
        "Freelance": tras_titulo("COUNTA de Tipologia"),
    }
    vol, _ = tras_titulo("Volumen RRSS")
    hor, _ = tras_titulo("SUM de Total Horas")
    t["RRSS"] = ([("Volumen de publicaciones", vol[0][1]), ("Horas dedicadas", hor[0][1])], 0)
    i = next(k for k, f in enumerate(filas) if f and str(f[0]).strip().lower() == "tiempo medio de entrega")
    entrega, _ = bloque(filas[:i] + [["Bdesign"] + filas[i][1:]], i - 1)
    t["Entrega"] = (entrega, 0)
    n = max(t[s][1] for s in ["Tipologia", "Negocio_Volumen", "Negocio_Horas", "Ciudad"]) + 1
    return {s: v[0] for s, v in t.items()}, n


# ── Escritura con el formato de la plantilla ───────────
def estilo(celda):
    return {k: copy(getattr(celda, k)) for k in ("font", "fill", "border", "alignment", "number_format")}


def aplicar(celda, est):
    for k, v in est.items():
        setattr(celda, k, copy(v))


def escribir(plantilla, tablas, n, salida):
    wb = openpyxl.load_workbook(plantilla)
    ultimo_mes, col_total = L(n + 1), n + 2

    def preparar(ws, titulo, primera, ncols, cabeceras):
        ult = ws.max_row
        est = {"titulo": estilo(ws["A1"]), "cab": estilo(ws["B3"]), "dato": estilo(ws["B4"]),
               "etiqueta": estilo(ws["A4"]), "tot_etq": estilo(ws.cell(ult, 1)), "tot": estilo(ws.cell(ult, 2)),
               "anchoA": ws.column_dimensions["A"].width}
        for rango in list(ws.merged_cells.ranges):
            ws.unmerge_cells(str(rango))
        ws.delete_rows(1, ws.max_row)
        ws["A1"] = titulo
        aplicar(ws["A1"], est["titulo"])
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
        for c, texto in enumerate([primera] + cabeceras, start=1):
            aplicar(ws.cell(3, c, texto), est["cab"])
        ws.column_dimensions["A"].width = est["anchoA"] or 22
        for c in range(2, ncols + 1):
            ws.column_dimensions[L(c)].width = 14
        return est

    def tabla(hoja, titulo, primera, rellenar_ceros=False, fila_total=True, etiquetas_negrita=False):
        ws = wb[hoja]
        est = preparar(ws, titulo, primera, col_total, MESES[:n] + ["Total YTD"])
        r = 4
        for nombre, vals in tablas[hoja]:
            aplicar(ws.cell(r, 1, nombre), est["etiqueta"] if etiquetas_negrita else est["dato"])
            for m in range(n):
                aplicar(ws.cell(r, 2 + m, vals.get(m, 0 if rellenar_ceros else None)), est["dato"])
            aplicar(ws.cell(r, col_total, f"=SUM(B{r}:{ultimo_mes}{r})"), est["dato"])
            r += 1
        if fila_total:
            aplicar(ws.cell(r, 1, "TOTAL"), est["tot_etq"])
            for c in range(2, col_total + 1):
                aplicar(ws.cell(r, c, f"=SUM({L(c)}4:{L(c)}{r - 1})"), est["tot"])

    tabla("Tipologia", "Volumen de trabajos por TIPOLOGÍA", "Tipología")
    tabla("Negocio_Volumen", "Volumen de trabajos por DEPARTAMENTO/NEGOCIO", "Departamento")
    tabla("Negocio_Horas", "HORAS dedicadas por DEPARTAMENTO/NEGOCIO", "Departamento")
    tabla("Ciudad", "Volumen de trabajos por CIUDAD", "Ciudad")
    tabla("Freelance", "Trabajos externalizados", None, rellenar_ceros=True, fila_total=False)
    tabla("RRSS", "REDES SOCIALES — Volumen y Horas", "Métrica", fila_total=False, etiquetas_negrita=True)

    # Entrega: sin columna Total YTD; MEDIA YTD = promedio de los meses con dato
    ws = wb["Entrega"]
    fila_media = next(r for r in range(1, ws.max_row + 1) if str(ws.cell(r, 1).value).upper().startswith("MEDIA"))
    media_etq, media_val = estilo(ws.cell(fila_media, 1)), estilo(ws.cell(fila_media, 2))
    est = preparar(ws, "Tiempo medio de ENTREGA (días)", "Métrica", n + 1, MESES[:n])
    r = 4
    for nombre, vals in tablas["Entrega"]:
        aplicar(ws.cell(r, 1, nombre), est["etiqueta"])
        for m in range(n):
            aplicar(ws.cell(r, 2 + m, vals.get(m)), est["dato"])
        r += 1
    aplicar(ws.cell(r, 1, "MEDIA YTD"), media_etq)
    ws.cell(r, 2, f"=AVERAGE(B4:{ultimo_mes}{r - 1})")
    for c in range(2, n + 2):
        aplicar(ws.cell(r, c), media_val)
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=n + 1)

    wb.save(salida)


if __name__ == "__main__":
    valores, plantilla, salida = sys.argv[1:4]
    tablas, n = leer_gsheet(json.load(open(valores)))
    for hoja, filas in tablas.items():
        print(f"{hoja:16} {len(filas):2} filas")
    print("meses:", ", ".join(MESES[:n]))
    escribir(plantilla, tablas, n, salida)
    print("guardado", salida)
