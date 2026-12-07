// Writes src/api/generated/schema.ts from the backend's OpenAPI spec (docs/api/openapi.json).
// Run with `npm run gen:api`; CI fails if the committed file differs from a fresh run.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import ts from 'typescript'
import openapiTS, { astToString } from 'openapi-typescript'

const here = path.dirname(fileURLToPath(import.meta.url))
const specPath = path.resolve(here, '../../docs/api/openapi.json')
const outPath = path.resolve(here, '../src/api/generated/schema.ts')

// Free-form dicts (Python Dict[str, Any]) become Record<string, any>, as the hand-written
// types had them, instead of Record<string, unknown>.
const anyRecord = ts.factory.createTypeReferenceNode('Record', [
    ts.factory.createKeywordTypeNode(ts.SyntaxKind.StringKeyword),
    ts.factory.createKeywordTypeNode(ts.SyntaxKind.AnyKeyword),
])

const ast = await openapiTS(new URL(`file://${specPath}`), {
    // A field with a default is optional in requests (pydantic fills it in).
    defaultNonNullable: false,
    transform(schema) {
        if (
            schema.type === 'object' &&
            schema.additionalProperties === true &&
            !schema.properties
        ) {
            return anyRecord
        }
        return undefined
    },
})

const header = `/**
 * GENERATED FILE, do not edit. Source: docs/api/openapi.json
 * Regenerate with \`make api-client\` (or \`npm run gen:api\` after exporting the spec).
 */

`
fs.mkdirSync(path.dirname(outPath), { recursive: true })
fs.writeFileSync(outPath, header + astToString(ast))
console.log(`Wrote ${path.relative(process.cwd(), outPath)}`)
