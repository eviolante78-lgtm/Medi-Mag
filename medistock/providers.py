"""Parametri SMTP dei principali gestori di posta (verificati su guide ufficiali/di settore, dic. 2026)."""

# nome -> (host, porta, nota per l'utente)
PROVIDERS = {
    "Gmail": ("smtp.gmail.com", 465,
              "Serve una «password per le app» (account Google con verifica in due passaggi), non la password normale."),
    "Libero": ("smtp.libero.it", 465, "Usa l'indirizzo completo (nome@libero.it) e la password di Libero Mail."),
    "Virgilio": ("out.virgilio.it", 465, "Usa l'indirizzo completo (nome@virgilio.it) e la password di Virgilio Mail."),
    "TIM / Alice (@tim.it)": ("smtp.tim.it", 587, "Per @tim.it. Usa indirizzo completo e password della casella."),
    "Alice (@alice.it)": ("out.alice.it", 587, "Per @alice.it. Usa indirizzo completo e password della casella."),
    "Yahoo": ("smtp.mail.yahoo.com", 465, "Serve una «password per le app» generata dalle impostazioni di sicurezza Yahoo."),
    "iCloud": ("smtp.mail.me.com", 587, "Serve una «password specifica per app» generata dal tuo ID Apple."),
    "Aruba": ("smtps.aruba.it", 465, "Per caselle con dominio proprio su Aruba (per @aruba.it usa smtp.aruba.it)."),
    "Aruba PEC": ("smtps.pec.aruba.it", 465, "Per caselle PEC Aruba."),
    "Outlook / Hotmail": ("smtp-mail.outlook.com", 587,
                          "Attenzione: Microsoft ha disattivato l'invio con sola password per gli account personali; "
                          "potrebbe non funzionare. Meglio usare un altro gestore."),
    "Altro (manuale)": ("", 587, "Inserisci server e porta forniti dal tuo gestore."),
}
CUSTOM = "Altro (manuale)"


def get(name: str):
    return PROVIDERS.get(name, PROVIDERS[CUSTOM])


def guess_from_email(email: str) -> str:
    """Indovina il gestore dal dominio dell'indirizzo (es. nome@libero.it -> Libero)."""
    dom = (email or "").rsplit("@", 1)[-1].strip().lower()
    table = {"gmail.com": "Gmail", "googlemail.com": "Gmail", "libero.it": "Libero", "inwind.it": "Libero",
             "blu.it": "Libero", "iol.it": "Libero", "virgilio.it": "Virgilio", "tim.it": "TIM / Alice (@tim.it)",
             "alice.it": "Alice (@alice.it)", "yahoo.com": "Yahoo", "yahoo.it": "Yahoo", "icloud.com": "iCloud",
             "me.com": "iCloud", "outlook.com": "Outlook / Hotmail", "outlook.it": "Outlook / Hotmail",
             "hotmail.com": "Outlook / Hotmail", "hotmail.it": "Outlook / Hotmail", "live.it": "Outlook / Hotmail",
             "live.com": "Outlook / Hotmail", "aruba.it": "Aruba", "pec.it": "Aruba PEC", "arubapec.it": "Aruba PEC"}
    return table.get(dom, CUSTOM)


def current(host: str, port) -> str:
    for name, (h, p, _) in PROVIDERS.items():
        if h and h == host and str(p) == str(port):
            return name
    for name, (h, _, _) in PROVIDERS.items():
        if h and h == host:
            return name
    return CUSTOM
