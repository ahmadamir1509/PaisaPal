import api from './api.js'

/** { items, catalog, overview, used, limit } */
export const listMemory = () => api.get('/memory').then((r) => r.data)
/** { context, text }: exactly what the assistant will be given about you */
export const getMemoryContext = () => api.get('/memory/context').then((r) => r.data)
/** Saving an existing key corrects it (never creates a duplicate). */
export const saveMemory = (key, value) => api.post('/memory', { key, value }).then((r) => r.data)
export const correctMemory = (id, value) => api.put(`/memory/${id}`, { value }).then((r) => r.data)
/** Does not delete: returns { status: 'approval_required', approval } */
export const requestForgetMemory = (id) => api.delete(`/memory/${id}`).then((r) => r.data)
