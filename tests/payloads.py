"""Antworten im echten Format der Paketdienste, mit erfundenen Nummern."""

DHL = "123456789012"
GLS = "12345678901"
HERMES = "12345678901234"


def dhl(step=5, delivered=True, text="Zustellung erfolgreich.", **details):
    return {
        "sendungen": [
            {
                "id": DHL,
                "sendungsdetails": {
                    "sendungsverlauf": {
                        "datumAktuellerStatus": "2026-12-21T12:34:05+01:00",
                        "status": text,
                        "fortschritt": step,
                        "maximalFortschritt": 5,
                        "events": [
                            {
                                "datum": "2026-12-18T15:48:08+01:00",
                                "status": "Angekündigt.",
                            },
                            {"datum": "2026-12-21T12:34:05+01:00", "status": text},
                        ],
                    },
                    "istZugestellt": delivered,
                    "ruecksendung": False,
                    **details,
                },
            }
        ],
        "rateLimited": False,
    }


DHL_NOT_FOUND = {
    "sendungen": [
        {
            "id": DHL,
            "sendungsdetails": {"sendungsverlauf": {"fortschritt": 0, "events": []}},
            "sendungNichtGefunden": {"keineDatenVerfuegbar": True},
        }
    ],
    "rateLimited": False,
}


def gls(code="INTRANSIT", arrival="23.12.2026, 11:30 - 15:30"):
    return {
        "tuStatus": [
            {
                "progressBar": {
                    "statusInfo": code,
                    "statusText": "Unterwegs",
                    "statusBar": [
                        {"imageStatus": "COMPLETE", "statusText": ""},
                        {
                            "imageStatus": "CURRENT",
                            "statusText": "Das Paket ist unterwegs zum Ziel-Paketzentrum.",
                        },
                    ],
                    "evtNos": ["0.0", "2.124"],
                    "retourFlag": False,
                },
                "arrivalTime": {
                    "name": "Zustellung voraussichtlich:",
                    "value": arrival,
                },
            }
        ]
    }


GLS_HISTORY = {
    "progressBar": {"statusInfo": "INTRANSIT", "statusText": "Unterwegs"},
    "history": [
        {"date": "2026-12-21", "time": "18:01:02", "evtDscr": "Im &#220;bergabezentrum"}
    ],
}
GLS_NOT_FOUND = {"lastError": "E206", "exceptionText": "kein Treffer"}


def hermes(code="SORTED", delivered=False):
    return [
        {
            "forecast": {
                "deliveryTimeFromUTC": "2026-12-22T13:25:00Z",
                "deliveryTimeToUTC": "2026-12-22T17:25:00Z",
            },
            "parcelAttributes": {"delivered": delivered},
            "parcelProgress": [
                {
                    "parcelStatus": "EDL_BOOKED_DROPOFF",
                    "historyText": "WunschAblageort gebucht.",
                    "timestamp": "2026-12-21T16:08:32.445Z",
                },
                {
                    "parcelStatus": code,
                    "historyText": "Die Sendung wurde sortiert.",
                    "timestamp": "2026-12-21T06:13:38.000Z",
                },
                {
                    "parcelStatus": "ANNOUNCED",
                    "historyText": "Angekündigt.",
                    "timestamp": "2026-12-17T19:35:24.562Z",
                },
            ],
        }
    ]


DPD_NOT_FOUND = (
    '<span id="ContentPlaceHolder1_labUnknowParcelHead">Entschuldigung</span>'
)
DPD = """
<span id="ContentPlaceHolder1_repParcelList_labParcelNo_0">x</span>
<span id="ContentPlaceHolder1_repParcelList_labDeliveryStatus_0">In Zustellung</span>
<span id="ContentPlaceHolder1_labStatusStartDate">29.12.</span>
<span id="ContentPlaceHolder1_labStatusOnTheRoadDate">30.12.</span>
<span id="ContentPlaceHolder1_labStatusDeliveryDepotDate">02.01.</span>
<span id="ContentPlaceHolder1_labStatusCarLoadDate">02.01.</span>
<span id="ContentPlaceHolder1_labStatusDeliveredDate"></span>
"""
