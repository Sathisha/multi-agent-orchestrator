/** The API's error message, for showing to the user. */
export function errorMessage(error: unknown, fallback = 'Something went wrong'): string {
    const detail = (error as any)?.response?.data?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg
    return (error as any)?.message || fallback
}
