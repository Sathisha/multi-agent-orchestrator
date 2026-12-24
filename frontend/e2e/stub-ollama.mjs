// A stand-in for Ollama, so the browser tests need no model and get the same answer every time.
// It answers every chat with "Stub reply to: <last user message>".
import { createServer } from 'node:http'

const PORT = Number(process.env.STUB_OLLAMA_PORT || 11435)
const MODEL = 'stub-model'

const readJson = async (req) => {
    let body = ''
    for await (const chunk of req) body += chunk
    return body ? JSON.parse(body) : {}
}

createServer(async (req, res) => {
    const send = (status, data) => {
        res.writeHead(status, { 'Content-Type': 'application/json' })
        res.end(JSON.stringify(data))
    }
    if (req.url === '/api/tags') {
        return send(200, { models: [{ name: MODEL, model: MODEL, size: 1, details: {} }] })
    }
    if (req.url === '/api/chat' && req.method === 'POST') {
        const { model, messages = [] } = await readJson(req)
        const question = messages.filter((m) => m.role === 'user').at(-1)?.content ?? ''
        return send(200, {
            model,
            created_at: new Date().toISOString(),
            message: { role: 'assistant', content: `Stub reply to: ${question}` },
            done: true,
            done_reason: 'stop',
            prompt_eval_count: 10,
            eval_count: 5,
        })
    }
    send(404, { error: `stub-ollama does not implement ${req.method} ${req.url}` })
}).listen(PORT, '127.0.0.1', () => console.log(`stub-ollama on http://127.0.0.1:${PORT}`))
