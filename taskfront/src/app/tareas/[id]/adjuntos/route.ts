import { config } from '@/lib/server/config'
import { clientIp, readSession } from '@/lib/server/session'

const MAX_MB = Number(process.env.MAX_UPLOAD_ATTACHMENT_MB ?? 10)

/**
 * Subida de un adjunto. No usa una Server Action (tienen un tope de 1 MB): reenvía el archivo a la
 * API con la sesión. Se exige que el pedido venga de esta misma app (protección CSRF; la cookie de
 * sesión además es SameSite=Lax). La API valida permisos, tipo real del archivo y tamaño.
 */
export async function POST(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const id = (await params).id
  if (!/^\d+$/.test(id)) return Response.json({ error: 'Tarea inválida.' }, { status: 400 })
  const origin = request.headers.get('origin')
  if (!origin || new URL(origin).host !== new URL(request.url).host) {
    return Response.json({ error: 'Pedido no permitido.' }, { status: 403 })
  }
  const length = Number(request.headers.get('content-length') ?? 0)
  if (length > (MAX_MB + 1) * 1024 * 1024) {
    return Response.json({ error: `El archivo no puede pesar más de ${MAX_MB} MB.` }, { status: 413 })
  }
  const session = await readSession()
  if (!session) return Response.json({ error: 'Tu sesión venció. Volvé a iniciar sesión.' }, { status: 401 })
  let form: FormData
  try {
    form = await request.formData()
  } catch {
    return Response.json({ error: 'No llegó ningún archivo.' }, { status: 400 })
  }
  const file = form.get('file')
  if (!(file instanceof File)) return Response.json({ error: 'Elegí un archivo.' }, { status: 400 })
  const body = new FormData()
  body.append('file', file, file.name)
  const headers: Record<string, string> = { Authorization: `Bearer ${session.access}`, Accept: 'application/json' }
  if (config.bffSecret) {
    headers['X-Velatrix-BFF'] = config.bffSecret
    const ip = await clientIp()
    if (ip) headers['X-Client-IP'] = ip
  }
  let upstream: Response
  try {
    upstream = await fetch(`${config.apiUrl}/tasks/${id}/attachments/`, { method: 'POST', headers, body, cache: 'no-store' })
  } catch {
    return Response.json({ error: 'No se pudo conectar. Revisá tu conexión e intentá de nuevo.' }, { status: 502 })
  }
  const data = await upstream.json().catch(() => null)
  if (upstream.ok) return Response.json(data, { status: 201 })
  // La API responde {"detail": "..."} o {"file": "..."} / {"file": ["..."]}.
  const record = data && typeof data === 'object' ? (data as Record<string, unknown>) : {}
  const first = (v: unknown) => (Array.isArray(v) ? v[0] : v)
  const detail = first(record.detail) ?? first(record.file)
  return Response.json({ error: typeof detail === 'string' ? detail : 'No se pudo adjuntar el archivo.' }, { status: upstream.status })
}
