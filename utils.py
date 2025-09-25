import os
import json
import time
import uuid
import base64
import logging
from vertexai import init
import functions_framework
from datetime import datetime
from mimetypes import guess_type
from google.cloud import bigquery, storage
import vertexai.preview.generative_models as generative_models
from vertexai.preview.generative_models import GenerativeModel, Part
from google.api_core.exceptions import GoogleAPIError, NotFound, BadRequest, Forbidden
import re
import pandas as pd

# Inicialización de Vertex AI
init(project="coomevamp-analitica-dev", location="us-central1")

def generate(document, mime_type, extra_instruction):

    if extra_instruction is None:
        prompt = f""" 
        """
    else:
        prompt = f""" 
        - Adicionalmente a las instrucciones descritas anteriormente, quiero que tengas muy en cuenta las siguientes instrucciones:
            * {extra_instruction}
        """

    text1 = """
        Eres un doctor especialista en extracción de entidades de documentos medicos. Dado un documento, tu tarea es extraer el valor de texto de las siguientes entidades:
        {"CIE10":"", "diagnostico":"", "CUPS":"","servicio":"","cantidad":"","tipo_id":"","identificacion":"","fecha_orden":"","id_remisor":"","remisor":""}
        tener en cuenta que, por una orden se pueden encontrar dos o más servicios solicitados. En este orden de ideas, se deberá
        entregar una fila por servicio en donde serán iguales los campos de Tipo ID usuario, Número ID usuario, fecha_orden, ID
        remisor y remisor. Ejemplo: una orden medica que contenga 10 servicios, se deberá entregar 10 líneas por dicha orden
        médica.
        - para el valor 'cantidad' regresar 1 en caso de encontrarlo.
        - Para el valor 'CIE10' Quiero que extraigas el codigo del diagnostico siguiendo las siguientes instrucciones:
            * Este puede venir con el nombre; Diagnostico, Diagnostico principal o CIE10.
            * En caso de que haya mas de uno traer solo el primero o el que sea el diagnostico principal.
            * EL valor de CIE10 siempre empieza con una letra asi que si encuentras un diagnostico que empieza con 1 cambialo por una I.
            * Este es un dato alfanumerico (es decir, que contenga letras y números), cuando encuentres un carácter que es ambiguo y podría ser tanto una 'I' mayúscula como un '1', por favor, prioriza la interpretación como la letra 'I' (i mayúscula), a menos que el contexto sea abrumadoramente claro de que es un '1' (uno)
            * En caso de no encontrarlo dejarlo como Null, en caso de no estar seguro de la extracción o no sea legible dejarlo como None. 
       
         - Para el valor 'Diagnostico' quiero que extraigas la descripción del diagnostico, este suele estar frente al CIE10 o frente a la plabra 'DX' cuando esta escrito a mano, en caso de no encontrarlo dejarlo como Null.
        - Para el valor 'CUPS' extrae el codigo del servicio o CUPS, este puede venir con el nombre; CUPS, Codigo, Servicio o nombre del servicio en caso de no encontrarlo dejarlo como Null.
        - Para el valor de 'servicio' es la descripción del servicio o CUPS, este puede venir frente al codigo del CUPS, este puede venir con el nombre; Descripción, Procedimiento, quiero que en caso de estar mal escrito lo corrijas con cups reales, en caso de no encontrarlo dejarlo como Null, en caso de no estar seguro de la extracción o sea muy poco legible regresar un None.
        - Para el valor 'remisor' Quiero que extraigas el nombre del remisor siguiendo las siguientes instrucciones:
            * Debes estraer el nombre de la clinica o compañia que esta en el logo.
            * Si no hay logo o este no tiene ningun nombre debes tomar el nombre de la clinica del titulo del documento.
            * Si no ninguna de las 2 intrucciones anteriores se cumple debes tomar los datos del doctor, Dr, Dra, nombre del medico o nombre del profesional.
            * En caso de no encontrarlo dejarlo como Null.      
        - Para el valor 'id_remisor' Quiero que extraigas id del remisor, esta puede ser un cc, rm o nit, compara bien los numeros para que evites confundir por ejemplo un 3 con un 8, en caso de no encontrarlo dejarlo como Null.
        
        - El valor de 'tipo_id' hace referencia al tipo de identificación el valor se debe ser el codigo basado en la siguiente información:
            Codigo	NombreDocumento
            CC	Cedula de Ciudadania
            TI	Tarjeta Identidad
            RC	Registro Civil
            NIT	No.i Tributaria
            CE	Cedula de Extranjeria
            PJ	Personeria Juridica
            ME	Menor de Edad
            MS	Menor sin i
            NIU	Numero de i Unico
            P	Pasaporte
            CD	CARNET DIPLOMATICO
            SC	Salvoconducto
            CN	Certificado Nacido Vivo
            PE	Permiso Especial Permanencia
            AS	Adulto Sin i
            PT	PERMISO POR PROTECCION TEMPORAL.  

        
        """ + prompt 

    #"application/pdf"
    try:
        document1 = Part.from_data(
                    mime_type=mime_type,
                    data=base64.b64decode(document)
                )
        # Configuracion de la generacion
        generation_config = {
            "max_output_tokens": 8192,
            "temperature": 0.3,
            "top_p": 0.95,
        }

        safety_settings = {
            generative_models.HarmCategory.HARM_CATEGORY_HATE_SPEECH: generative_models.HarmBlockThreshold.BLOCK_ONLY_HIGH,
            generative_models.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: generative_models.HarmBlockThreshold.BLOCK_ONLY_HIGH,
            generative_models.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: generative_models.HarmBlockThreshold.BLOCK_ONLY_HIGH,
            generative_models.HarmCategory.HARM_CATEGORY_HARASSMENT: generative_models.HarmBlockThreshold.BLOCK_ONLY_HIGH,
        }

        model = GenerativeModel(
            "gemini-2.5-flash"
        )
        
        responses = model.generate_content(
            [text1, "-Se debe seguir el esquema JSON durante la extraccion.", 
             "-Los valores solo deben incluir cadenas de texto encontradas en el documento.",
             "-Generar null para las entidades que falten.",
             "-Las fechas deben ser proporcionadas en el formato d-m-yyyy, utilizando siempre numeros para los meses (e.g., 5-07-2024 para el 5 de julio de 2024). No se deben usar nombres o abreviaturas de meses.", document1],
            generation_config=generation_config,
            safety_settings=safety_settings,
            stream=True,
        )

        result = ""
        for response in responses:
            result += response.text
        
        result_clean = (result.strip().strip('```json').strip('```').strip().replace('}{', '},{'))
        return result_clean

    except GoogleAPIError as e:
        logging.error(f"Error: Problema con la API de Google Cloud. Detalles: {e}")
        return None
    except Exception as e:
        logging.error(f"Error inesperado: {e}")
        return None


def prestadores(data):

    # Separar prestadores
    prestadores = data['prestadores']

    # Prestador ejecutor (posición 0)
    ejecutor = prestadores[0]
    df_data = {
        f"ejecutor_{k}": v for k, v in ejecutor['homologado'].items()
    }
    df_data["ejecutor_confiabilidad"] = ejecutor["confiabilidad"]
    df_data["ejecutor_nivel"] = ejecutor["nivel"]

    # Prestadores remisores (resto)
    for i, remisor in enumerate(prestadores[1:], start=1):
        for k, v in remisor['homologado'].items():
            df_data[f"remisor_{k}"] = v
        df_data[f"remisor_confiabilidad"] = remisor["confiabilidad"]
        df_data[f"remisor_nivel"] = remisor["nivel"]

    # Convertir a DataFrame de una sola fila
    df = pd.DataFrame([df_data])

    return df

def certificacion(data):
  # Campos que se deben conservar como están
  confiabilidad_keys = {
      "confiabilidad", 
      "ejecutor_confiabilidad", 
      "remisor_confiabilidad", 
      "diagnostico_confiabilidad",
       "nivel", 
      "ejecutor_nivel", 
      "remisor_nivel", 
      "diagnostico_nivel"
  }

  # Transformación
  nuevo_data = []

  if isinstance(data, str):
    data = json.loads(data)

  for item in data:
      print(item)

      nuevo_item = {}
      for key, value in item.items():
          if key in confiabilidad_keys:
              nuevo_item[key] = value
          else:
              nuevo_item[key] = {
                  "valor": value,
                  "fecha_certificacion": None,
                  "certificacion": "none"
              }

      nuevo_data.append(nuevo_item)

  return (json.dumps(nuevo_data, indent=2, ensure_ascii=False))