import { useQuery } from '@tanstack/react-query'
import { getModelRetirements, ModelRetirement } from '../api/llmModels'

/** Saving or deleting an agent, workflow or model changes the answer, so it is refetched on every visit. */
export const MODEL_RETIREMENTS_KEY = ['modelRetirements']

// One array, so that memos depending on the result don't rerun on every render.
const NONE: ModelRetirement[] = []

/** Models in use that OpenAI is shutting down; empty until known or if the request fails. */
export const useModelRetirements = (): ModelRetirement[] =>
    useQuery({ queryKey: MODEL_RETIREMENTS_KEY, queryFn: getModelRetirements }).data ?? NONE
