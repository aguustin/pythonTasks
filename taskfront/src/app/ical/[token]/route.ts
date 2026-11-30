import { djangoFetch } from '@/lib/server/django'

/**
 * Calendario suscribible (iCal) sin sesión: Google Calendar, Outlook o Apple Calendar piden esta
 * dirección cada tanto. El enlace secreto identifica a la persona; la API decide qué mostrar.
 */
export async function GET(_request: Request, { params }: { params: Promise<{ token: string }> }) {
  const token = (await params).token.replace(/\.ics$/, '')
  if (!/^[A-Za-z0-9_-]{20,64}$/.test(token)) return new Response('No encontrado', { status: 404 })
  const res = await djangoFetch<string>(`/calendar/${token}.ics`)
  if (!res.ok) {
    return new Response(res.status === 429 ? 'Demasiadas solicitudes' : 'No encontrado', { status: res.status === 429 ? 429 : 404 })
  }
  return new Response(String(res.data), {
    headers: {
      'Content-Type': 'text/calendar; charset=utf-8',
      'Cache-Control': 'private, max-age=900',
      'Content-Disposition': 'inline; filename="mis-tareas.ics"',
    },
  })
}
