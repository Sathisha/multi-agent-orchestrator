import { api, type Schemas } from './typed'

// Types come from the backend's OpenAPI spec (see ./typed.ts).
// The API key is write-only: responses carry has_api_key instead.
export type LLMModel = Schemas['LLMModelResponse']
export type LLMModelCreate = Schemas['LLMModelCreate']
export type LLMModelUpdate = Schemas['LLMModelUpdate']
export type ModelRetirement = Schemas['ModelRetirementResponse']

// A model reported by Ollama's /api/tags (the backend passes it through untyped).
export interface OllamaModel {
    name: string;
    model: string; // The model identifier used by Ollama
    modified_at: string;
    size: number;
    digest: string;
    details: Record<string, any>;
}

export const getModels = (): Promise<LLMModel[]> =>
    api.get('/api/v1/llm-models/')

/** Models in use that OpenAI has shut down or will. */
export const getModelRetirements = (): Promise<ModelRetirement[]> =>
    api.get('/api/v1/llm-models/retirements')

export const createModel = (data: LLMModelCreate): Promise<LLMModel> =>
    api.post('/api/v1/llm-models/', { body: data })

export const updateModel = (id: string, data: LLMModelUpdate): Promise<LLMModel> =>
    api.put('/api/v1/llm-models/{model_id}', { path: { model_id: id }, body: data })

export const deleteModel = async (id: string): Promise<void> => {
    await api.delete('/api/v1/llm-models/{model_id}', { path: { model_id: id } })
}

export const discoverOllamaModels = (): Promise<OllamaModel[]> =>
    api.get('/api/v1/llm-models/discover-ollama') as Promise<OllamaModel[]>

export const testLLMModel = (modelId: string, prompt: string, system_prompt?: string): Promise<{ job_id: string; status: string }> =>
    api.post('/api/v1/llm-models/test', { body: { model_id: modelId, prompt, system_prompt } }) as Promise<{ job_id: string; status: string }>

export const getTestStatus = (jobId: string): Promise<any> =>
    api.get('/api/v1/llm-models/test/{job_id}', { path: { job_id: jobId } })
