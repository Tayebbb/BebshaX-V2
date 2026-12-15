"""Translate the checked-in C-02 schemas into Zod without a runtime dependency."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "apps/web/src/api/contract"
OUT.mkdir(parents=True, exist_ok=True)
ALLOWED = set("""
$id $schema $defs $ref title description type required additionalProperties properties
anyOf allOf const enum items minItems maxItems uniqueItems minLength maxLength pattern
minimum maximum format default
""".split())


def literal(value):
    return json.dumps(value, ensure_ascii=False)


def zod(schema, names, level=0):
    if unsupported := schema.keys() - ALLOWED:
        raise ValueError(f"Unsupported keywords: {unsupported}")
    if "$ref" in schema:
        return names[schema["$ref"].removeprefix("#/$defs/")] + "Schema"
    if "const" in schema:
        return f'z.literal({literal(schema["const"])})'
    if "enum" in schema:
        return f'z.enum({literal(schema["enum"])})'
    if "anyOf" in schema:
        return "z.union([" + ", ".join(zod(s, names, level) for s in schema["anyOf"]) + "])"
    kind = schema["type"]
    if isinstance(kind, list):
        return "z.union([" + ", ".join(zod({"type": k, **({"items": {}} if k == "array" else {})}, names, level) for k in kind) + "])"
    if kind == "object":
        if "properties" not in schema:
            value = schema.get("additionalProperties")
            return f"z.record(z.string(), {zod(value, names, level) if isinstance(value, dict) else 'z.unknown()'})"
        factory = "strictObject" if schema.get("additionalProperties") is False else "looseObject"
        required = schema.get("required", [])
        indent = "  " * level
        props = [
            f"{indent}  {key}: {zod(value, names, level + 1)}"
            + ("" if key in required else ".optional()")
            for key, value in schema["properties"].items()
        ]
        return f"z.{factory}({{\n" + ",\n".join(props) + f",\n{indent}}})"
    if kind == "array":
        expression = f'z.array({zod(schema["items"], names, level) if schema["items"] else "z.unknown()"})'
    else:
        expression = {
            "integer": "z.int()", "number": "z.number()", "null": "z.null()",
            "string": "z.string()", "boolean": "z.boolean()",
        }[kind]
    for keyword, method in (
        ("minLength", "min"), ("maxLength", "max"), ("minimum", "min"),
        ("maximum", "max"), ("minItems", "min"), ("maxItems", "max"),
    ):
        if keyword in schema:
            expression += f".{method}({schema[keyword]})"
    if "pattern" in schema:
        expression += f'.regex(new RegExp({literal(schema["pattern"])}))'
    if "format" in schema:
        if schema["format"] != "date-time":
            raise ValueError(schema["format"])
        expression = "z.iso.datetime({ offset: true })"
    if schema.get("uniqueItems"):
        expression += '.refine(values => new Set(values).size === values.length, "Duplicate items")'
    return expression


def pascal(name):
    return "".join(part.capitalize() for part in name.split("_"))


def declaration(name, expression):
    return f"export const {name}Schema = {expression}\nexport type {name} = z.infer<typeof {name}Schema>\n"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


header = "// Generated from contracts/ by scripts/generate-agent-contracts.py.\nimport { z } from 'zod'\n\n"
agent = []
for path in sorted((ROOT / "contracts/agent").glob("*.schema.json")):
    schema = read(path)
    definitions = schema.pop("$defs", {})
    prefix = "Tool" if definitions and "tools" in path.name else ""
    names = {key: prefix + pascal(key) for key in definitions}
    agent.extend(declaration(names[k], zod(v, names)) for k, v in definitions.items())
    if "type" in schema:
        name = "PanelResponseOutput" if schema["title"] == "PanelResponse" else schema["title"]
        agent.append(declaration(name, zod(schema, names)))
(OUT / "agent.generated.ts").write_text(header + "\n".join(agent), encoding="utf-8")

schema = read(ROOT / "contracts/events.schema.json")
definitions = schema.pop("$defs")
names = {key: "Event" + pascal(key.removeprefix("p_")) for key in definitions}
names.update(mode="RunMode", node="Node", run_status="RunStatus", failure="RunFailure", error_code="RunFailureCode")
checks = schema.pop("allOf")
events = [declaration(names[k], zod(v, names)) for k, v in definitions.items()]
events.append(declaration("RunEventEnvelope", zod(schema, names)))
entries = {}
for check in checks:
    condition = check["if"]["properties"]["type"]
    fields = check["then"]["properties"]
    for event in condition.get("enum", [condition.get("const")]):
        entry = entries.setdefault(event, {})
        for key, value in fields.items():
            if "required" in value:
                previous = entry[key]
                entry[key] = previous + ".required({ " + ", ".join(f"{k}: true" for k in value["required"]) + " })"
            else:
                entry[key] = zod(value, names)
variants = [
    f'  {literal(event)}: RunEventEnvelopeSchema.extend({{ type: z.literal({literal(event)}), '
    + ", ".join(f"{k}: {v}" for k, v in fields.items()) + " }),"
    for event, fields in entries.items()
]
events.append("export const runEventSchemas = {\n" + "\n".join(variants) + "\n}\n")
events.append("""export type RunEventType = keyof typeof runEventSchemas
export type KnownRunEvent = z.infer<(typeof runEventSchemas)[RunEventType]>
export const RunEventSchema = RunEventEnvelopeSchema.superRefine((event, ctx) => {
  if (event.id !== event.run_id + ':' + event.seq) {
    ctx.addIssue({ code: 'custom', path: ['id'], message: 'Event ID must match run_id and seq' })
  }
  if (Object.hasOwn(runEventSchemas, event.type)) {
    const decoded = runEventSchemas[event.type as RunEventType].safeParse(event)
    if (!decoded.success) decoded.error.issues.forEach(issue =>
      ctx.addIssue({ code: 'custom', path: issue.path, message: issue.message }))
  }
})
export type RunEvent = z.infer<typeof RunEventSchema>
""")
(OUT / "events.generated.ts").write_text(header + "\n".join(events), encoding="utf-8")
