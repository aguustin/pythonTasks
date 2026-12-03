import type { Metadata } from 'next'

import { logout, logoutEverywhere } from '@/app/(workspace)/actions'
import { CalendarFeed } from '@/components/integrations/CalendarFeed'
import { LogoutForm, PushToggle } from '@/components/notifications/PushControls'
import { ThemeChoice } from '@/components/theme/ThemeChoice'
import { Button } from '@/components/ui/Button'
import { Card, PageBar, PageBody } from '@/components/ui/PageHeader'
import { ChangePasswordForm, ProfileForm } from '@/components/workspace/WorkspaceForms'
import { requireUser } from '@/lib/server/dal'

export const metadata: Metadata = { title: 'Perfil y apariencia' }

/** S11 — Perfil, contraseña, apariencia y sesiones. */
export default async function ProfilePage() {
  const user = await requireUser()
  return (
    <>
      <PageBar title="Perfil y apariencia" meta={user.email} />
      <PageBody className="grid gap-5 lg:grid-cols-2">
        <Card label="Cuenta" title="Tus datos">
          <ProfileForm fullName={user.full_name} email={user.email} />
        </Card>
        <Card label="Apariencia" title="Tema" description="Se guarda en este dispositivo y solo para Projects.">
          <ThemeChoice />
        </Card>
        <Card label="Avisos" title="Avisos en este dispositivo" description="Notificaciones del celular o la computadora, como las de otras apps.">
          <PushToggle />
        </Card>
        <Card label="Integraciones" title="Calendario" description="Tus tareas con vencimiento en Google Calendar, Outlook o Apple Calendar.">
          <CalendarFeed />
        </Card>
        <Card label="Seguridad" title="Contraseña" description="Al cambiarla se cierran las sesiones en tus otros dispositivos.">
          <ChangePasswordForm />
        </Card>
        <Card label="Seguridad" title="Sesiones" description="Si usaste Projects en un dispositivo compartido o lo perdiste, cerrá todas las sesiones.">
          <div className="flex flex-wrap gap-3">
            <LogoutForm action={logout}>
              <Button type="submit" variant="secondary">Cerrar sesión en este dispositivo</Button>
            </LogoutForm>
            <LogoutForm action={logoutEverywhere}>
              <Button type="submit" variant="danger">Cerrar sesión en todos los dispositivos</Button>
            </LogoutForm>
          </div>
        </Card>
      </PageBody>
    </>
  )
}
