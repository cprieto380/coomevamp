from google.cloud import bigquery
from datetime import datetime
import json

def insert_data(solicitud, procesado, clasificacion, campos):
    client = bigquery.Client()
    dataset_id = "coomeva_data"
    table_id = "extraccion"
    table_ref = f"coomevamp-analitica-dev.{dataset_id}.{table_id}"

    query_max_fila = f"SELECT COALESCE(MAX(fila), 0) + 1 AS nueva_fila FROM `{table_ref}`"
    nueva_fila = list(client.query(query_max_fila).result())[0].nueva_fila

    fecha_actual = datetime.utcnow().isoformat()

    campos_json = json.dumps(campos)
    campos_verificados_json = json.dumps({})  # vacío

    merge_query = f"""
    MERGE `{table_ref}` T
    USING (
      SELECT
        {nueva_fila} AS fila,
        @solicitud AS solicitud,
        TIMESTAMP('{fecha_actual}') AS fecha_procesamiento,
        @procesado AS procesado,
        @clasificacion AS clasificacion,
        @campos AS campos,
        @campos_verificados AS campos_verificados,
        TIMESTAMP('{fecha_actual}') AS fecha_actualizacion
    ) S
    ON T.fila = S.fila
    WHEN MATCHED THEN
      UPDATE SET
        solicitud = S.solicitud,
        fecha_procesamiento = S.fecha_procesamiento,
        procesado = S.procesado,
        clasificacion = S.clasificacion,
        campos = S.campos,
        campos_verificados = S.campos_verificados,
        fecha_actualizacion = S.fecha_actualizacion
    WHEN NOT MATCHED THEN
      INSERT (
        fila, solicitud, fecha_procesamiento, procesado, clasificacion,
        campos, campos_verificados, fecha_actualizacion
      )
      VALUES (
        S.fila, S.solicitud, S.fecha_procesamiento, S.procesado, S.clasificacion,
        S.campos, S.campos_verificados, S.fecha_actualizacion
      )
    """

    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("solicitud", "STRING", solicitud),
            bigquery.ScalarQueryParameter("procesado", "STRING", procesado),
            bigquery.ScalarQueryParameter("clasificacion", "STRING", clasificacion),
            bigquery.ScalarQueryParameter("campos", "JSON", campos_json),
            bigquery.ScalarQueryParameter("campos_verificados", "JSON", campos_verificados_json),
        ]
    )

    query_job = client.query(merge_query, job_config=job_config)
    query_job.result()  # Espera a que finalice
    print(f"Fila {nueva_fila} insertada o actualizada exitosamente.")


def get_last_instruction():

    dataset_id = "coomeva_data"
    table_id = "refinamiento_instrucciones"
    table_ref = f"coomevamp-analitica-dev.{dataset_id}.{table_id}"

    client = bigquery.Client()

    query = f"""
        SELECT instruction
        FROM `{table_ref}`
        ORDER BY created_at DESC
        LIMIT 1
    """

    query_job = client.query(query)
    results = query_job.result()

    for row in results:
        return row["instruction"]

    return None
