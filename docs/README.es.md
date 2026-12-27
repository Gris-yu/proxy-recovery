# Proxy Recovery

Gestión de proxies autoalojados con recuperación, para personas y agentes de IA.

[English](../README.md) · [Español](README.es.md) · [简体中文](README.zh-CN.md)

**Versión alfa temprana; no está lista para producción.** El objetivo es
reconstruir el servicio en B con una copia cifrada guardada fuera de A, incluso
cuando A no está disponible, y después verificar una conexión real del cliente.
Las pruebas actuales usan procesos separados en la misma máquina. No equivalen
a una recuperación entre VPS ni a una prueba de importación en un móvil.

El idioma predeterminado es inglés en todos los sistemas. Para elegir español,
usa `--lang es`; el idioma del sistema no cambia esta decisión. Los nombres de
campos JSON, comandos y códigos de error se mantienen estables en inglés.

## Inicio rápido en un laboratorio local

Necesitas Python 3.11+ y un ejecutable de sing-box **1.12.12** obtenido de su
publicación oficial. Comprueba su origen y su suma SHA256. Este proyecto no
distribuye el ejecutable de terceros. Trabaja en un directorio privado fuera
del repositorio: allí se crearán claves, copias y configuraciones privadas.

```text
python -m pip install ".[mcp]"
vpnctl --lang es --help
vpnctl init --output service.json --protocol hysteria2
vpnctl keygen --output recovery.key
vpnctl bundle create --spec service.json --key recovery.key --output initial.prb --artifact windows-amd64 RUTA_DEL_EJECUTABLE SHA256_ESPERADO
```

Copia `examples/host.local.windows.json` a `a.json` y `b.json`. Asigna nombres
distintos y puertos libres diferentes en sus mapas `ports`.

```text
vpnctl recover plan --bundle initial.prb --key recovery.key --host a.json --output plan-a.json
vpnctl recover apply --bundle initial.prb --key recovery.key --host a.json --plan plan-a.json --state state-a --allow-write
vpnctl client verify --bundle initial.prb --key recovery.key --host a.json --protocol hysteria2 --work probe-a
vpnctl backup --host a.json --state state-a --key recovery.key --output backup.prb
vpnctl lab stop --state state-a --allow-write
vpnctl recover plan --bundle backup.prb --key recovery.key --host b.json --output plan-b.json
vpnctl recover apply --bundle backup.prb --key recovery.key --host b.json --plan plan-b.json --state state-b --allow-write
vpnctl client verify --bundle backup.prb --key recovery.key --host b.json --protocol hysteria2 --work probe-b
vpnctl client export --bundle backup.prb --key recovery.key --host b.json --protocol hysteria2 --output client-b.json
vpnctl lab stop --state state-b --allow-write
```

`client verify` solicita una página HTTPS de example.com de forma predeterminada.
Las pruebas automatizadas usan un servidor HTTPS privado local. Los directorios
de prueba `probe-a` y `probe-b` deben ser nuevos. Iniciar el servidor no demuestra
por sí solo que el cliente pueda conectarse.

Guarda la clave separada de la copia y comprueba que puedas recuperarla desde
otra computadora. Las configuraciones exportadas y los directorios de laboratorio
contienen secretos sin cifrar; protégelos con permisos adecuados. El certificado
autofirmado de Hysteria2 se fija explícitamente en la configuración del cliente;
no se desactiva la validación TLS. La renovación automática no está implementada.

## IA y límites

```text
vpnctl mcp serve --workspace RUTA_ABSOLUTA_PRIVADA
```

MCP es de solo lectura por defecto. `--allow-host b.json` autoriza ese perfil
específico, vinculado a su contenido al iniciar el servidor. No devuelve claves
ni permite ejecutar comandos arbitrarios. El proceso MCP no es un entorno aislado
del sistema operativo: el directorio y el código instalado deben ser de confianza.

El ejecutor SSH/systemd es experimental y solo debe usarse en máquinas desechables.
Todavía no están verificados Linux real, VPS públicos ni clientes móviles. No se
incluyen cuotas, conmutación automática, suscripciones, interfaz gráfica ni una
garantía de tiempo de recuperación. Consulta el [manual de recuperación](recovery.md),
la [compatibilidad](compatibility.md) y la [hoja de ruta](../ROADMAP.md).
