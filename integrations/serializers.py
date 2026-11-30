from rest_framework import serializers

from boards.models import Board
from integrations.models import Webhook
from integrations.webhooks import UnsafeURL, check_url


class WebhookSerializer(serializers.ModelSerializer):
    board = serializers.PrimaryKeyRelatedField(queryset=Board.objects.all(), required=False, allow_null=True)
    board_title = serializers.CharField(source='board.title', read_only=True, default=None)

    class Meta:
        model = Webhook
        fields = ['id', 'url', 'events', 'board', 'board_title', 'enabled', 'created_at',
                  'last_delivery_at', 'last_status', 'last_error', 'failures']
        read_only_fields = ['id', 'created_at', 'last_delivery_at', 'last_status', 'last_error', 'failures']

    def validate_url(self, value):
        try:
            check_url(value)
        except UnsafeURL as exc:
            raise serializers.ValidationError(str(exc)) from exc
        return value

    def validate_events(self, value):
        if not isinstance(value, list) or not value:
            raise serializers.ValidationError('Elegí al menos un evento.')
        if any(e not in Webhook.Event.values for e in value):
            raise serializers.ValidationError('Evento desconocido.')
        return sorted(set(value))

    def validate_board(self, value):
        if value is not None and value.organization_id != self.context['org_id']:
            raise serializers.ValidationError('Ese proyecto no es de la organización.')
        return value

    def update(self, instance, validated_data):
        if validated_data.get('enabled') and not instance.enabled:
            validated_data['failures'] = 0  # al reactivarlo, se empieza de cero
        return super().update(instance, validated_data)
