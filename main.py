import functions_framework
import pandas as pd
from datetime import datetime
import json
import traceback
from utils import generate, prestadores, certificacion
from db import insert_data, get_last_instruction
from homologacion import homologacion

@functions_framework.http
def procesar_imagen(request):
    try:
        request_json = request.get_json(silent=True)
        if not request_json:
            return {"status": "error", "message": "El cuerpo de la solicitud debe ser JSON."}, 400

        # Validación de campos obligatorios
        campos_obligatorios = ["imagen_base64", "numero_solicitud", "sucursal", "prestador", "mime_type"]
        for campo in campos_obligatorios:
            if not request_json.get(campo):
                return {"status": "error", "message": f"El campo '{campo}' es obligatorio."}, 400

        # Extracción de campos
        imagen_base64 = request_json["imagen_base64"]
        numero_solicitud = request_json["numero_solicitud"]
        sucursal = request_json["sucursal"]
        prestador = request_json["prestador"]
        mime_type = request_json["mime_type"]
        vigencia_raw = request_json.get("vigencia_remision")
        extra_data = request_json.get("extra_data")
        try:
            vigencia_remision = int(vigencia_raw) if vigencia_raw not in (None, "") else 30
        except ValueError:
            vigencia_remision = 30

        # Procesamiento inicial
        extra_instruction = get_last_instruction()
        result = generate(imagen_base64, mime_type, extra_instruction)
        data = json.loads(result.replace("'", '"'))

        if isinstance(data, list) and len(data) > 0 and isinstance(data[0], list):
            data = data[0]
        elif not isinstance(data, list):
            data = [data]

        df = pd.DataFrame(data).head(1)
        df['fecha_orden_dt'] = pd.to_datetime(df['fecha_orden'])
        dias_transcurridos = (pd.to_datetime(datetime.now().date()) - df['fecha_orden_dt']).dt.days.iloc[0]
        remision = 'vencida' if dias_transcurridos > vigencia_remision else 'vigente'

        # Extraer campos clave
        CIE10 = df.at[0, 'CIE10']
        diagnostico = df.at[0, 'diagnostico']
        id_remisor = df.at[0, 'id_remisor']
        remisor = df.at[0, 'remisor']

        df.drop(columns=['CUPS', 'servicio', 'CIE10', 'diagnostico', 'fecha_orden_dt'], inplace=True)
        nulls = df.isnull().sum().sum()

        if nulls == 0:
            clasificacion = 'En grabación'
        else:
            clasificacion = 'Validar'

        # Homologación
        data_homologada = homologacion(data, prestador, remisor, id_remisor, sucursal, CIE10, diagnostico)
        procedimientos = data_homologada.get('procedimientos', [])
        diagnosticos = data_homologada.get('diagnosticos', [])

        # Data prestador
        df_prestador = prestadores(data_homologada)
        df = pd.concat([df, df_prestador], axis=1)

        # Diagnósticos
        df_diagnosticos = pd.DataFrame([
            {f"diagnostico_{k}": v for k, v in d['homologado'].items()} | {"diagnostico_confiabilidad": d['confiabilidad'], "diagnostico_nivel": d['nivel']}
            for d in diagnosticos
        ])
        df = pd.concat([df, df_diagnosticos], axis=1)

        # Procedimientos
        df_procedimientos = pd.DataFrame([
            {**item['homologado'], 'confiabilidad': item['confiabilidad'], "nivel": item['nivel']}
            for item in procedimientos
        ])
        df_replicado = pd.concat([df] * len(df_procedimientos), ignore_index=True)
        df_final = pd.concat([df_procedimientos.reset_index(drop=True), df_replicado.reset_index(drop=True)], axis=1)

        # Certificación
        json_data = df_final.to_json(orient='records')
        json_return = certificacion(json_data)

        # Registro en BD
        try:
            insert_data(numero_solicitud, "True", "En grabación", result)
        except Exception as e:
            print("Error al insertar en BD:", e)

        return {
            "status": "success",
            "datos_extraidos": result,
            "data": str(json_return),
            "remision": remision,
            "clasificacion": clasificacion,
            "extra_data":extra_data
        }, 200

    except Exception as e:
        print("Error:", traceback.format_exc())
        return {
            "status": "error",
            "message": "Se produjo un error al procesar la imagen.",
            "error": str(e)
        }, 500
