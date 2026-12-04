import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from workspaces.plans import PLAN_CHOICES, default_plan


class Organization(models.Model):
    """Empresa, local o equipo. Un usuario puede pertenecer a varias."""

    class ProjectCreation(models.TextChoices):
        # D4: quién puede crear (y duplicar) proyectos. Los invitados nunca pueden.
        MEMBERS = 'members', 'Integrantes, administradores y propietarios'
        MANAGERS = 'managers', 'Solo administradores y propietarios'

    name = models.CharField('nombre', max_length=120)
    project_creation = models.CharField(
        'quién crea proyectos', max_length=10, choices=ProjectCreation.choices, default=ProjectCreation.MEMBERS,
    )
    # Plan de suscripción (workspaces.plans). Lo cambia el cobro (incremento 2) o el admin de Django.
    plan = models.CharField('plan', max_length=12, choices=PLAN_CHOICES, default=default_plan)
    # Prueba gratis del plan (organizaciones nuevas): hasta esta fecha, si no pagó antes.
    trial_ends_at = models.DateTimeField('fin de la prueba', null=True, blank=True)
    # Pagado hasta (lo extiende cada cobro aprobado). Vacío y sin prueba = plan asignado a mano.
    paid_until = models.DateTimeField('pagado hasta', null=True, blank=True)
    # Canceló la suscripción: al terminar lo pagado pasa a Gratis (sin período de gracia).
    cancel_at_period_end = models.BooleanField(default=False)
    # Último aviso de cobro enviado por email (evita repetirlo): p. ej. "trial_ending:2026-12-30".
    billing_notice = models.CharField(max_length=60, blank=True, default='')
    # Retención: días que se guardan la actividad, la auditoría y los avisos (None = sin límite).
    RETENTION_OPTIONS = (90, 180, 365, 730)
    retention_days = models.PositiveIntegerField('retención (días)', null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'organización'
        verbose_name_plural = 'organizaciones'
        ordering = ['name', 'id']

    def __str__(self):
        return self.name


class OrgRole(models.TextChoices):
    OWNER = 'owner', 'Propietario'
    ADMIN = 'admin', 'Administrador'
    MEMBER = 'member', 'Integrante'
    # Persona externa (cliente, proveedor): solo ve los proyectos a los que la agregan
    # explícitamente (directo o por un equipo), nunca los abiertos a toda la organización.
    GUEST = 'guest', 'Invitado'


ORG_MANAGER_ROLES = (OrgRole.OWNER, OrgRole.ADMIN)


class Membership(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='memberships')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='memberships')
    role = models.CharField('rol', max_length=10, choices=OrgRole.choices, default=OrgRole.MEMBER)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'miembro'
        verbose_name_plural = 'miembros'
        ordering = ['joined_at', 'id']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'user'], name='unique_membership'),
        ]

    def __str__(self):
        return f'{self.user} @ {self.organization} ({self.role})'

    @property
    def is_manager(self):
        return self.role in ORG_MANAGER_ROLES

    @property
    def is_guest(self):
        return self.role == OrgRole.GUEST


class Team(models.Model):
    """Grupo de integrantes para dar acceso a proyectos de una vez (no es un contenedor)."""

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='teams')
    name = models.CharField('nombre', max_length=60)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'equipo'
        verbose_name_plural = 'equipos'
        ordering = ['name', 'id']
        constraints = [models.UniqueConstraint(fields=['organization', 'name'], name='team_unique_name_per_org')]

    def __str__(self):
        return self.name


class TeamMember(models.Model):
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='members')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='team_memberships')
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['added_at', 'id']
        constraints = [models.UniqueConstraint(fields=['team', 'user'], name='team_member_unique')]


def _new_token():
    return secrets.token_urlsafe(32)


def _default_expiration():
    return timezone.now() + timedelta(days=settings.INVITATION_EXPIRATION_DAYS)


class Invitation(models.Model):
    """
    Link de invitación a una organización. Es de un solo uso.
    Si tiene `email`, solo puede aceptarla un usuario con ese email.
    """

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pendiente'
        ACCEPTED = 'accepted', 'Aceptada'
        REVOKED = 'revoked', 'Revocada'
        EXPIRED = 'expired', 'Vencida'

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='invitations')
    email = models.EmailField('email', blank=True, default='')
    role = models.CharField(
        'rol', max_length=10,
        choices=[(OrgRole.ADMIN, OrgRole.ADMIN.label), (OrgRole.MEMBER, OrgRole.MEMBER.label),
                 (OrgRole.GUEST, OrgRole.GUEST.label)],
        default=OrgRole.MEMBER,
    )
    token = models.CharField(max_length=64, unique=True, default=_new_token, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=_default_expiration)
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+'
    )
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'invitación'
        verbose_name_plural = 'invitaciones'
        ordering = ['-created_at']

    def __str__(self):
        return f'Invitación a {self.organization} ({self.email or "link abierto"})'

    @property
    def status(self):
        if self.accepted_at:
            return self.Status.ACCEPTED
        if self.revoked_at:
            return self.Status.REVOKED
        if self.expires_at <= timezone.now():
            return self.Status.EXPIRED
        return self.Status.PENDING

    @property
    def is_usable(self):
        return self.status == self.Status.PENDING

    @property
    def url(self):
        return f'{settings.FRONTEND_URL}/invitacion/{self.token}'


class AuditEvent(models.Model):
    """Evento de auditoría de la organización (workspaces.audit)."""

    class Verb(models.TextChoices):
        ORG_CREATED = 'org_created', 'Creó la organización'
        ORG_UPDATED = 'org_updated', 'Cambió la configuración'
        MEMBER_JOINED = 'member_joined', 'Se sumó a la organización'
        MEMBER_ROLE_CHANGED = 'member_role_changed', 'Cambió el rol de un integrante'
        MEMBER_REMOVED = 'member_removed', 'Quitó a un integrante'
        MEMBER_LEFT = 'member_left', 'Salió de la organización'
        INVITATION_CREATED = 'invitation_created', 'Creó una invitación'
        INVITATION_REVOKED = 'invitation_revoked', 'Revocó una invitación'
        TEAM_CREATED = 'team_created', 'Creó un equipo'
        TEAM_RENAMED = 'team_renamed', 'Renombró un equipo'
        TEAM_DELETED = 'team_deleted', 'Eliminó un equipo'
        TEAM_MEMBER_ADDED = 'team_member_added', 'Sumó a alguien a un equipo'
        TEAM_MEMBER_REMOVED = 'team_member_removed', 'Sacó a alguien de un equipo'
        PROJECT_CREATED = 'project_created', 'Creó un proyecto'
        PROJECT_DELETED = 'project_deleted', 'Eliminó un proyecto'
        PROJECT_ARCHIVED = 'project_archived', 'Archivó un proyecto'
        PROJECT_RESTORED = 'project_restored', 'Restauró un proyecto'
        PROJECT_ACCESS_CHANGED = 'project_access_changed', 'Cambió el acceso de un proyecto'
        PROJECT_MEMBER_ADDED = 'project_member_added', 'Sumó a alguien a un proyecto'
        PROJECT_MEMBER_UPDATED = 'project_member_updated', 'Cambió un permiso en un proyecto'
        PROJECT_MEMBER_REMOVED = 'project_member_removed', 'Quitó a alguien de un proyecto'
        ORG_WEBHOOK_CREATED = 'org_webhook_created', 'Creó un webhook'
        ORG_WEBHOOK_DELETED = 'org_webhook_deleted', 'Eliminó un webhook'
        ORG_PLAN_CHANGED = 'org_plan_changed', 'Cambió el plan'
        ORG_SUBSCRIPTION_CANCELLED = 'org_subscription_cancelled', 'Canceló la suscripción'

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='audit_events')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    actor_name = models.CharField(max_length=150, blank=True, default='')  # copia: sobrevive si se borra la cuenta
    verb = models.CharField(max_length=40, choices=Verb.choices)
    target = models.CharField(max_length=200, blank=True, default='')
    data = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['organization', '-created_at'])]
