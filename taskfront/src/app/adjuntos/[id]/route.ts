import { config } from '@/lib/server/config'
import { readSession } from '@/lib/server/session'

/**
 * Descarga de un adjunto (privado). Pasa por la sesión: la API verifica el acceso al proyecto en
 * cada pedido y nunca se expone la dirección del almacenamiento. ?inline=1 muestra imágenes y PDF.
 */
export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const id = (await params).id
  if (!/^\d+$/.test(id)) return new Response('No encontrado', { status: 404 })
  const session = await readSession()
  if (!session) return new Response('Sesión vencida', { status: 401 })
  const inline = new URL(request.url).searchParams.get('inline') === '1'
  const headers: Record<string, string> = { Authorization: `Bearer ${session.access}` }
  if (config.bffSecret) headers['X-Velatrix-BFF'] = config.bffSecret
  let upstream: Response
  try {
    upstream = await fetch(`${config.apiUrl}/attachments/${id}/download/${inline ? '?inline=1' : ''}`, { headers, cache: 'no-store' })
  } catch {
    return new Response('No se pudo conectar', { status: 502 })
  }
  if (!upstream.ok || !upstream.body) return new Response('No encontrado', { status: upstream.status === 401 ? 401 : 404 })
  const out = new Headers({
    'Content-Type': upstream.headers.get('content-type') ?? 'application/octet-stream',
    'Content-Disposition': upstream.headers.get('content-disposition') ?? 'attachment',
    // Nunca en caché: en un equipo compartido, otra sesión podría ver un adjunto ya abierto.
    'Cache-Control': 'private, no-store',
    'X-Content-Type-Options': 'nosniff',
  })
  const length = upstream.headers.get('content-length')
  if (length) out.set('Content-Length', length)
  return new Response(upstream.body, { headers: out })
}
