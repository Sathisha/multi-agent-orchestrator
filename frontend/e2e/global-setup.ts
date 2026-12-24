import { adminApi, post } from './api'
import { MODEL_NAME, OLLAMA_URL } from './settings'

/** Registers the stand-in model once, so agents can be created on it. */
export default async function globalSetup() {
    const api = await adminApi()
    const models: { name: string }[] = await (await api.get('/api/v1/llm-models/')).json()
    if (!models.some((m) => m.name === MODEL_NAME)) {
        await post(api, '/llm-models/', { name: MODEL_NAME, provider: 'ollama', api_base: OLLAMA_URL })
    }
    await api.dispose()
}
