import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from . import __version__, bundle, lab, service
from .errors import RecoveryError
from .i18n import messages
from .models import HostProfile, Payload, Plan, ServiceSpec
from .render import client_config
from .storage import atomic_write, canonical, load_json


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise RecoveryError("CONFIG_INVALID")


def parser(msg):
    root = Parser(description=msg["title"])
    root.add_argument("--version", action="version", version=__version__)
    root.add_argument("--lang", choices=["en", "es", "zh-CN"], default="en")
    root.add_argument("--json", action="store_true", help="stable machine-readable output")
    sub = root.add_subparsers(dest="command", required=True)
    for name in (
        "init",
        "keygen",
        "bundle",
        "doctor",
        "recover",
        "status",
        "backup",
        "client",
        "lab",
        "mcp",
        "schema",
        "diagnostics",
        "job",
        "uninstall",
    ):
        item = sub.add_parser(name, help=msg[name], description=msg[name])
        if name in ("init", "keygen", "schema"):
            item.add_argument("--output", type=Path, required=True)
        if name == "init":
            item.add_argument("--interactive", action="store_true")
            item.add_argument("--name", default="personal-proxy")
            item.add_argument("--protocol", choices=["vless", "hysteria2", "both"], default="hysteria2")
        if name == "bundle":
            action = item.add_subparsers(dest="action", required=True)
            create = action.add_parser("create")
            create.add_argument("--spec", type=Path, required=True)
            create.add_argument("--key", type=Path, required=True)
            create.add_argument("--output", type=Path, required=True)
            create.add_argument(
                "--artifact",
                nargs=3,
                action="append",
                required=True,
                metavar=("PLATFORM", "BINARY", "SHA256"),
            )
            verify = action.add_parser("verify")
            verify.add_argument("--bundle", type=Path, required=True)
            verify.add_argument("--key", type=Path, required=True)
            rotate = action.add_parser("rotate")
            for flag in ("bundle", "key", "output"):
                rotate.add_argument("--" + flag, type=Path, required=True)
            rotate.add_argument("--mode", choices=["identity", "certificate"], required=True)
            rotate.add_argument("--days", type=int, default=365)
        if name in ("diagnostics", "job", "uninstall"):
            item.add_argument("--host", type=Path, required=True)
            item.add_argument("--state", type=Path, required=True)
            if name == "diagnostics":
                item.add_argument("--output", type=Path, required=True)
            else:
                if name == "job":
                    item.add_argument("action", choices=["reconcile"])
                item.add_argument("--job-id", required=True)
                item.add_argument("--allow-write", action="store_true")
        if name in ("doctor", "backup", "status"):
            item.add_argument("--host", type=Path, required=True)
            item.add_argument("--state", type=Path, required=True)
            if name == "doctor":
                item.add_argument("--spec", type=Path, required=True)
            if name == "status":
                item.add_argument("--job-id")
            if name == "backup":
                item.add_argument("--key", type=Path, required=True)
                item.add_argument("--output", type=Path, required=True)
        if name in ("recover", "client"):
            action = item.add_subparsers(dest="action", required=True)
            for verb in ["plan", "apply"] if name == "recover" else ["export", "verify"]:
                cmd = action.add_parser(verb)
                for flag in ("bundle", "key", "host"):
                    cmd.add_argument("--" + flag, type=Path, required=True)
                if verb == "apply":
                    cmd.add_argument("--plan", type=Path, required=True)
                    cmd.add_argument("--state", type=Path, required=True)
                    cmd.add_argument("--allow-write", action="store_true")
                elif verb == "verify":
                    cmd.add_argument("--state", type=Path)
                    cmd.add_argument("--work", type=Path, required=True)
                    cmd.add_argument("--url", default="https://example.com/")
                    cmd.add_argument("--ca-file")
                    cmd.add_argument("--protocol", choices=["vless", "hysteria2"], required=True)
                else:
                    cmd.add_argument("--output", type=Path, required=True)
                if verb == "export":
                    cmd.add_argument("--protocol", choices=["vless", "hysteria2"], required=True)
                    cmd.add_argument("--local-port", type=int, default=1080)
        if name == "lab":
            item.add_argument("action", choices=["stop"])
            item.add_argument("--state", type=Path, required=True)
            item.add_argument("--allow-write", action="store_true")
        if name == "mcp":
            item.add_argument("action", choices=["serve"])
            item.add_argument("--workspace", type=Path, required=True)
            item.add_argument("--allow-host", action="append", default=[])
    return root


def execute(args):
    command = args.command
    if command == "init":
        protocols = ["vless", "hysteria2"] if args.protocol == "both" else [args.protocol]
        spec = ServiceSpec(
            name=args.name,
            protocols=protocols,
            ports={p: 24443 if p == "vless" else 24444 for p in protocols},
        )
        if args.interactive:
            if args.json:
                raise RecoveryError("CONFIG_INVALID")
            from .wizard import configure

            spec = configure(messages(args.lang))
        atomic_write(args.output, canonical(spec.model_dump()))
        return {"stage": "configured", "protocols": protocols}
    if command == "keygen":
        bundle.new_key(args.output)
        return {"stage": "key_created", "store_separately": True}
    if command == "schema":
        atomic_write(
            args.output,
            canonical(
                {
                    "service": ServiceSpec.model_json_schema(),
                    "host": HostProfile.model_json_schema(),
                    "plan": Plan.model_json_schema(),
                }
            ),
        )
        return {"stage": "exported"}
    if command == "bundle":
        if args.action == "create":
            return service.create_bundle(args.spec, args.key, args.output, args.artifact)
        if args.action == "rotate":
            return bundle.rotate(args.bundle, args.key, args.output, mode=args.mode, days=args.days)
        return bundle.summary(bundle.open_bundle(args.bundle, args.key))
    if command == "diagnostics":
        result = service.diagnostics(args.host, args.state)
        atomic_write(args.output, canonical(result))
        return {"stage": "diagnostics_exported", "network_check_performed": False}
    if command == "job":
        host = service.host_from(args.host)
        if host.transport != "local":
            import re

            if not args.allow_write:
                raise RecoveryError("WRITE_NOT_AUTHORIZED")
            if not re.fullmatch(r"[a-f0-9]{32}", args.job_id):
                raise RecoveryError("CONFIG_INVALID")
            from .remote import invoke

            return invoke(host, {"action": "reconcile", "job_id": args.job_id, "allow_write": True})
        return service.reconcile_local(args.state, args.job_id, allow_write=args.allow_write)
    if command == "uninstall":
        import re

        if not args.allow_write:
            raise RecoveryError("WRITE_NOT_AUTHORIZED")
        if not re.fullmatch(r"[a-f0-9]{32}", args.job_id):
            raise RecoveryError("CONFIG_INVALID")
        host = service.host_from(args.host)
        if host.transport == "local":
            return lab.uninstall(args.state, args.job_id)
        from .remote import invoke

        return invoke(host, {"action": "uninstall", "job_id": args.job_id, "allow_write": True})
    if command == "recover":
        if args.action == "plan":
            return service.plan_recovery(args.bundle, args.key, args.host, args.output)
        return service.apply_plan(
            args.plan, args.bundle, args.key, args.host, args.state, allow_write=args.allow_write
        )
    if command in ("doctor", "backup", "status"):
        host = service.host_from(args.host)
        if command == "doctor":
            spec = ServiceSpec.model_validate(load_json(args.spec))
            ports = {**spec.ports, **host.ports}
            if host.transport == "local":
                return lab.preflight(host, ports)
            from .remote import doctor

            return doctor(host, ports)
        if command == "backup":
            if host.transport == "local":
                payload = lab.backup_payload(args.state)
            else:
                from .remote import invoke

                payload = Payload.model_validate(invoke(host, {"action": "backup"}))
            # Snapshot time updates; logical credentials remain unchanged.
            payload = payload.model_copy(update={"created_utc": bundle.now()})
            bundle.seal(payload, args.key, args.output)
            return bundle.summary(payload)
        if host.transport == "local":
            if args.job_id:
                import re

                if not re.fullmatch(r"[a-f0-9]{32}", args.job_id):
                    raise RecoveryError("CONFIG_INVALID")
                return load_json(args.state / "jobs" / (args.job_id + ".json"))
            return lab.status(args.state)
        if not args.job_id:
            raise RecoveryError("CONFIG_INVALID")
        from .remote import invoke

        return invoke(host, {"action": "status", "job_id": args.job_id})
    if command == "client":
        if args.action == "verify":
            return service.verify_client(
                args.bundle,
                args.key,
                args.host,
                args.work,
                args.protocol,
                args.url,
                ca_file=args.ca_file,
                state=args.state,
            )
        payload, host = bundle.open_bundle(args.bundle, args.key), service.host_from(args.host)
        config = client_config(payload, host, args.protocol, args.local_port)
        atomic_write(args.output, canonical(config))
        return {"stage": "client_exported", "contains_credentials": True, "client_verified": False}
    if command == "lab":
        if not args.allow_write:
            raise RecoveryError("WRITE_NOT_AUTHORIZED")
        return lab.stop(args.state)
    if command == "mcp":
        from .mcp_server import serve

        serve(args.workspace, args.allow_host)
        return None
    raise RecoveryError("CONFIG_INVALID")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    language = (
        argv[argv.index("--lang") + 1] if "--lang" in argv and argv.index("--lang") + 1 < len(argv) else None
    )
    msg = messages(language)
    try:
        args = parser(msg).parse_args(argv)
        result = execute(args)
        if result is not None:
            value = {"schema_version": 1, "ok": True, "result": result}
            if not args.json:
                value["message"] = msg["success"]
            print(json.dumps(value, ensure_ascii=False, indent=2))
        return 0
    except (RecoveryError, ValidationError, OSError, ValueError, EOFError, ImportError) as exc:
        code = exc.code if isinstance(exc, RecoveryError) else "CONFIG_INVALID"
        error = {
            "schema_version": 1,
            "ok": False,
            "error": {"code": code, "retryable": getattr(exc, "retryable", False)},
        }
        if "--json" not in argv:
            error["message"] = msg.get(code, msg["OPERATION_FAILED"])
        print(json.dumps(error, ensure_ascii=False), file=sys.stderr)
        return 2 if code == "CONFIG_INVALID" else 1


if __name__ == "__main__":
    sys.exit(main())
