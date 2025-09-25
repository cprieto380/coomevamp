import requests

def homologacion(result, prestador, remisor, id_remisor, sucursal, CIE10, diagnostico):
    url = "https://coomevamp-homologav1-908418344094.us-central1.run.app/coomevamp/v1/homologar"

    payload = {
        "procedimientos":result,
        "prestadores": [
            {
                "prestador": prestador,
                "sucursal": sucursal,
                "nit": ""
            },
            {
                "prestador": remisor,
                "sucursal": "",
                "nit": id_remisor
            }
        ],
        "diagnosticos": [
            {
                "codigo": CIE10,
                "descripcion": diagnostico
            }
        ]
    }

    print(payload)
    response = requests.post(url, json=payload)

    return response.json()