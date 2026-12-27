from .models import ServiceSpec


def configure(messages, *, ask=None):
    ask = ask or input
    name = ask(messages["prompt_name"] + " [personal-proxy]: ").strip() or "personal-proxy"
    choice = ask(messages["prompt_protocol"] + " [hysteria2]: ").strip() or "hysteria2"
    protocols = ["vless", "hysteria2"] if choice == "both" else [choice]
    ports = {}
    for protocol in protocols:
        default = 24443 if protocol == "vless" else 24444
        value = ask(f"{messages['prompt_port']} {protocol} [{default}]: ").strip()
        ports[protocol] = int(value) if value else default
    server_name = ask(messages["prompt_server_name"] + " [recovery.invalid]: ").strip() or "recovery.invalid"
    handshake = "www.example.com"
    if "vless" in protocols:
        handshake = ask(messages["prompt_handshake"] + " [www.example.com]: ").strip() or handshake
    return ServiceSpec(
        name=name, protocols=protocols, ports=ports, server_name=server_name, reality_handshake=handshake
    )
