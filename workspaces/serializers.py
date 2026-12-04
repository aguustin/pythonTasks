from rest_framework import serializers

from accounts.serializers import UserPublicSerializer
from workspaces import plans
from workspaces.models import AuditEvent, Invitation, Membership, Organization, OrgRole


class OrganizationSerializer(serializers.ModelSerializer):
    my_role = serializers.CharField(read_only=True)
    members_count = serializers.IntegerField(read_only=True)
    plan_name = serializers.SerializerMethodField()
    plan_features = serializers.SerializerMethodField()
    account = serializers.SerializerMethodField()
    plan = serializers.SerializerMethodField()  # el efectivo (Gratis si terminó la prueba)

    class Meta:
        model = Organization
        fields = ['id', 'name', 'created_at', 'my_role', 'members_count', 'project_creation', 'retention_days',
                  'plan', 'plan_name', 'plan_features', 'account']
        read_only_fields = ['id', 'created_at']

    def get_plan_name(self, obj):
        return plans.plan_of(obj).name

    def get_plan(self, obj):
        return plans.plan_of(obj).code

    def get_account(self, obj):
        return plans.account(obj)

    def get_plan_features(self, obj):
        return sorted(plans.plan_of(obj).features)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('El nombre es obligatorio.')
        return value

    def validate_retention_days(self, value):
        if value is not None and value not in Organization.RETENTION_OPTIONS:
            raise serializers.ValidationError('Elegí 90, 180, 365 o 730 días, o sin límite.')
        return value


class AuditEventSerializer(serializers.ModelSerializer):
    actor = UserPublicSerializer(read_only=True)
    verb_display = serializers.CharField(source='get_verb_display', read_only=True)

    class Meta:
        model = AuditEvent
        fields = ['id', 'verb', 'verb_display', 'actor', 'actor_name', 'target', 'data', 'ip', 'created_at']
        read_only_fields = fields


class MembershipSerializer(serializers.ModelSerializer):
    user = UserPublicSerializer(read_only=True)

    class Meta:
        model = Membership
        fields = ['id', 'user', 'role', 'joined_at']
        read_only_fields = ['id', 'user', 'joined_at']


class InvitationSerializer(serializers.ModelSerializer):
    status = serializers.CharField(read_only=True)
    url = serializers.CharField(read_only=True)
    created_by = UserPublicSerializer(read_only=True)
    accepted_by = UserPublicSerializer(read_only=True)

    class Meta:
        model = Invitation
        fields = [
            'id', 'email', 'role', 'token', 'url', 'status',
            'created_by', 'created_at', 'expires_at', 'accepted_by', 'accepted_at',
        ]
        read_only_fields = [
            'id', 'token', 'url', 'status', 'created_by', 'created_at',
            'expires_at', 'accepted_by', 'accepted_at',
        ]

    def validate_email(self, value):
        return value.strip().lower()

    def validate_role(self, value):
        if value == OrgRole.OWNER:
            raise serializers.ValidationError('No se puede invitar como propietario.')
        return value


class InvitationPublicSerializer(serializers.ModelSerializer):
    """Lo que ve alguien que abre el link, antes de aceptar (incluso sin sesión)."""

    organization_name = serializers.CharField(source='organization.name', read_only=True)
    invited_by = serializers.SerializerMethodField()
    status = serializers.CharField(read_only=True)

    class Meta:
        model = Invitation
        fields = ['organization_name', 'invited_by', 'email', 'role', 'status', 'expires_at']
        read_only_fields = fields

    def get_invited_by(self, obj):
        return obj.created_by.full_name if obj.created_by else None
