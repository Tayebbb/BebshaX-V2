import { readFileSync, writeFileSync } from 'node:fs'
import { z } from 'zod'
import * as entities from '../src/api/contract/entities.ts'
import { ErrorEnvelopeSchema, operations, SourceUrlSchema, ResearchPlanSchema, RunModeSchema, RunStatusSchema, NodeSchema, RunFailureSchema } from '../src/api/contract/index.ts'
import { errorStatus } from '../src/api/errors.ts'

const registry = z.registry<{ id: string }>()
function register(name: string, schema: z.ZodType) {
  if (!registry.has(schema)) registry.add(schema, { id: name.replace(/Schema$/, '') })
}
for (const [name, schema] of Object.entries(entities)) {
  if (schema instanceof z.ZodType) register(name, schema)
}
for (const [name, schema] of Object.entries({ ErrorEnvelopeSchema, ResearchPlanSchema, RunModeSchema, RunStatusSchema, NodeSchema, RunFailureSchema })) {
  register(name, schema)
}

const ref = (name: string) => '#/components/schemas/' + name
const schemaRef = (schema: z.ZodType) => ({ $ref: ref(registry.get(schema)!.id) })
const errorResponses = Object.groupBy(Object.entries(errorStatus), ([, status]) => status)
const failureResponses = Object.fromEntries(Object.entries(errorResponses).map(([code, entries]) => [code, {
  description: entries!.map(([name]) => name).join(', '),
  ...(code === '429' && { headers: { 'Retry-After': { schema: { type: 'integer', minimum: 0 }, description: 'Retry delay in seconds' } } }),
  content: { 'application/json': { schema: schemaRef(ErrorEnvelopeSchema) } },
}]))
const failures = Object.fromEntries(Object.keys(failureResponses).map(code => [code, { $ref: '#/components/responses/Http' + code }]))

const paths: Record<string, Record<string, unknown>> = {}
for (const [operationId, operation] of Object.entries(operations)) {
  const op = operation as import('../src/api/contract/operations.ts').OperationDefinition
  const name = operationId[0].toUpperCase() + operationId.slice(1)
  const parameters = []
  for (const [where, object] of [['path', op.path], ['query', op.query], ['header', op.headers]] as const) {
    if (!object) continue
    for (const [key, value] of Object.entries(object.shape)) {
      const { $schema: _dialect, ...schema } = z.toJSONSchema(value)
      parameters.push({ name: key, in: where, required: where === 'path' || !value.isOptional(), schema })
    }
  }
  let requestBody
  if (op.body) {
    register(name + 'Request', op.body)
    requestBody = {
      required: true,
      content: operationId === 'createSource' ? {
        'application/json': { schema: schemaRef(SourceUrlSchema) },
        'multipart/form-data': {
          schema: {
            type: 'object', required: ['file'], properties: { file: { type: 'string', format: 'binary' } },
            description: 'PDF, TXT or MD, at most 10 MB.',
          },
        },
      } : { 'application/json': { schema: schemaRef(op.body) } },
    }
  }
  const status = op.status ?? 200
  let success: Record<string, unknown> = { description: 'Success' }
  if (op.media === 'text/event-stream') {
    success = {
      description: 'Ordered SSE frames; id equals run_id:seq. A closed, already consumed stream may return 204.',
      content: { 'text/event-stream': {
        schema: { type: 'string' }, 'x-sse-event-schema': { $ref: '../contracts/events.schema.json' },
      } },
    }
  } else if (status !== 204) {
    register(name + 'Response', op.response)
    success.content = { [op.media ?? 'application/json']: { schema: schemaRef(op.response) } }
  }
  const errors = op.public ? { 503: failures['503'] } : failures
  const responses: Record<string, unknown> = { [status]: success, ...errors }
  if (op.media === 'text/event-stream') responses['204'] = { description: 'Terminal stream has no remaining events' }
  const methods = paths[op.route] ??= {}
  methods[op.method.toLowerCase()] = {
    operationId, ...(op.public && { security: [] }), ...(parameters.length && { parameters }),
    ...(requestBody && { requestBody }), responses,
  }
}

// Zod exports the named HTTP schemas and their references from one registry.
const { schemas: converted } = z.toJSONSchema(registry, {
  uri: ref,
  override: ({ jsonSchema }) => {
    if (jsonSchema.enum?.includes('OTHER')) {
      jsonSchema.enum = jsonSchema.enum.filter(value => value !== 'OTHER')
      jsonSchema['x-unknown-enum'] = 'OTHER'
    }
  },
})
const schemas = Object.fromEntries(Object.entries(converted).map(([name, { $schema: _dialect, $id: _id, ...schema }]) => [name, schema]))
const document = {
  openapi: '3.1.0',
  info: {
    title: 'BebshaX frontend HTTP contract', version: '1.0.0',
    description: 'Phase 3 client expectations. Backend confirmation is tracked in ASSUMPTIONS.md.',
  },
  servers: [{ url: '/' }],
  security: [{ FirebaseBearer: [] }],
  paths,
  components: {
    securitySchemes: { FirebaseBearer: { type: 'http', scheme: 'bearer', bearerFormat: 'Firebase ID token' } },
    responses: Object.fromEntries(Object.entries(failureResponses).map(([code, response]) => ['Http' + code, response])),
    schemas,
  },
}

// JSON-quoted scalars are YAML-compatible and keep the generator dependency-free.
function yaml(value: unknown, level = 0): string {
  const indent = '  '.repeat(level)
  if (Array.isArray(value)) {
    if (!value.length || value.every(item => item === null || typeof item !== 'object')) return JSON.stringify(value)
    return '\n' + value.map(item => {
      const child = yaml(item, level + 1)
      return indent + '- ' + child.trimStart()
    }).join('\n')
  }
  if (value && typeof value === 'object') {
    if (!Object.keys(value).length) return '{}'
    return '\n' + Object.entries(value).map(([key, item]) => {
      const child = yaml(item, level + 1)
      const name = /^[A-Za-z_][A-Za-z0-9_]*$/.test(key) && !['null', 'true', 'false', 'on', 'off', 'yes', 'no'].includes(key)
        ? key : JSON.stringify(key)
      return indent + name + ':' + (child.startsWith('\n') ? child : ' ' + child)
    }).join('\n')
  }
  return JSON.stringify(value)
}
const output = new URL('../../../docs-analysis/openapi.yaml', import.meta.url)
const content = '# Generated by apps/web/scripts/generate-openapi.ts\n' + yaml(document).trimStart() + '\n'
if (process.argv.includes('--check')) {
  if (readFileSync(output, 'utf8').replace(/\r\n/g, '\n') !== content) throw new Error('OpenAPI is out of date. Run npm run contract:openapi.')
} else {
  writeFileSync(output, content)
}
