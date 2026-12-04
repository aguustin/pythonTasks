from django.conf import settings
from rest_framework import serializers

from accounts.models import User
from accounts.serializers import UserPublicSerializer
from boards.access import RoleCache, board_role, has_role
from boards.custom_fields import clean_custom_value, visible_custom
from boards.models import Activity, AutomationRule, Board, BoardMember, BoardRole, BoardTeam, Category, ChecklistItem, Column, Comment, CustomField, Label, Priority, Task
from workspaces.models import Membership, Team


class ColumnSerializer(serializers.ModelSerializer):
    class Meta:
        model = Column
        fields = ['id', 'name', 'color', 'position', 'is_done']
        read_only_fields = ['id', 'position']

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('El nombre es obligatorio.')
        return value


class BoardSerializer(serializers.ModelSerializer):
    created_by = UserPublicSerializer(read_only=True)
    my_role = serializers.SerializerMethodField()
    organization_name = serializers.CharField(source='organization.name', read_only=True)
    # Avance (anotado en la consulta; ver boards.views.with_progress)
    tasks_total = serializers.IntegerField(read_only=True, default=0)
    tasks_done = serializers.IntegerField(read_only=True, default=0)
    tasks_overdue = serializers.IntegerField(read_only=True, default=0)
    is_favorite = serializers.BooleanField(read_only=True, default=False)
    # Líderes: permiso explícito de administrador en el proyecto (los propietarios y
    # administradores de la organización lo son de todos, por eso no se listan acá).
    leads = serializers.SerializerMethodField()

    class Meta:
        model = Board
        fields = [
            'id', 'organization', 'organization_name', 'title', 'description', 'color', 'image',
            'visibility', 'organization_role', 'status', 'start_date', 'due_date', 'archived_at',
            'tasks_total', 'tasks_done', 'tasks_overdue', 'is_favorite', 'leads',
            'created_by', 'created_at', 'updated_at', 'my_role',
        ]
        read_only_fields = ['id', 'archived_at', 'created_by', 'created_at', 'updated_at']

    def validate(self, attrs):
        start = attrs.get('start_date', getattr(self.instance, 'start_date', None))
        due = attrs.get('due_date', getattr(self.instance, 'due_date', None))
        if start and due and due < start:
            raise serializers.ValidationError({'due_date': 'El fin previsto no puede ser anterior al inicio.'})
        return attrs

    def get_leads(self, obj):
        members = getattr(obj, 'lead_members', None)
        if members is None:
            members = obj.members.filter(role=BoardRole.ADMIN).select_related('user')
        return UserPublicSerializer([m.user for m in members], many=True).data

    def get_my_role(self, obj):
        cache = self.context.get('role_cache')
        if cache is not None:
            return cache.role(obj)
        return board_role(self.context['request'].user, obj)

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('El título es obligatorio.')
        return value

    def validate_image(self, value):
        if value and value.size > settings.MAX_UPLOAD_IMAGE_MB * 1024 * 1024:
            raise serializers.ValidationError(f'La imagen no puede pesar más de {settings.MAX_UPLOAD_IMAGE_MB} MB.')
        return value

    def validate_organization(self, value):
        if self.instance is not None and value.pk != self.instance.organization_id:
            raise serializers.ValidationError('No se puede mover un tablero a otra organización.')
        return value


class BoardDetailSerializer(BoardSerializer):
    columns = ColumnSerializer(many=True, read_only=True)

    class Meta(BoardSerializer.Meta):
        fields = BoardSerializer.Meta.fields + ['columns']


class BoardMemberSerializer(serializers.ModelSerializer):
    user = UserPublicSerializer(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), source='user', write_only=True
    )

    class Meta:
        model = BoardMember
        fields = ['id', 'user', 'user_id', 'role', 'added_at']
        read_only_fields = ['id', 'added_at']

    def validate(self, attrs):
        board = self.context['board']
        user = attrs.get('user')
        if self.instance is None:
            if not Membership.objects.filter(organization_id=board.organization_id, user=user).exists():
                raise serializers.ValidationError({'user_id': 'La persona no es integrante de la organización.'})
            if BoardMember.objects.filter(board=board, user=user).exists():
                raise serializers.ValidationError({'user_id': 'El usuario ya es miembro del tablero.'})
        elif user is not None and user.pk != self.instance.user_id:
            raise serializers.ValidationError({'user_id': 'No se puede cambiar el usuario.'})
        return attrs


class BoardTeamSerializer(serializers.ModelSerializer):
    team_id = serializers.PrimaryKeyRelatedField(source='team', queryset=Team.objects.all(), write_only=True, required=False)
    team = serializers.SerializerMethodField()

    class Meta:
        model = BoardTeam
        fields = ['id', 'team', 'team_id', 'role', 'added_at']
        read_only_fields = ['id', 'added_at']

    def get_team(self, access):
        return {
            'id': access.team_id, 'name': access.team.name,
            'members': UserPublicSerializer([m.user for m in access.team.members.all()], many=True).data,
        }

    def validate(self, attrs):
        board = self.context['board']
        team = attrs.get('team')
        if self.instance is None:
            if team is None:
                raise serializers.ValidationError({'team_id': 'Elegí un equipo.'})
            if team.organization_id != board.organization_id:
                raise serializers.ValidationError({'team_id': 'El equipo no es de esta organización.'})
            if BoardTeam.objects.filter(board=board, team=team).exists():
                raise serializers.ValidationError({'team_id': 'Ese equipo ya tiene acceso.'})
        elif team is not None and team.pk != self.instance.team_id:
            raise serializers.ValidationError({'team_id': 'No se puede cambiar el equipo.'})
        return attrs


class LabelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Label
        fields = ['id', 'name', 'color']

    def validate_name(self, value):
        value = ' '.join(value.split())
        if not value:
            raise serializers.ValidationError('Poné un nombre para la etiqueta.')
        clash = Label.objects.filter(board=self.context['board'], name__iexact=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError('Ya hay una etiqueta con ese nombre en el proyecto.')
        return value


class AutomationRuleSerializer(serializers.ModelSerializer):
    """Regla de automatización. Cada acción exige solo su dato; el resto se limpia."""

    column = serializers.PrimaryKeyRelatedField(queryset=Column.objects.all(), required=False, allow_null=True)
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), required=False, allow_null=True)
    label = serializers.PrimaryKeyRelatedField(queryset=Label.objects.all(), required=False, allow_null=True)
    summary = serializers.SerializerMethodField()

    class Meta:
        model = AutomationRule
        fields = ['id', 'trigger', 'column', 'action', 'audience', 'user', 'label', 'priority', 'days', 'enabled', 'summary', 'created_at']
        read_only_fields = ['id', 'summary', 'created_at']

    def get_summary(self, rule):
        from boards.automations import describe
        return describe(rule)

    def validate(self, attrs):
        board = self.context['board']
        A, T = AutomationRule.Action, AutomationRule.Trigger
        merged = {f: attrs.get(f, getattr(self.instance, f, None)) for f in
                  ['trigger', 'column', 'action', 'audience', 'user', 'label', 'priority', 'days']}
        if self.instance and set(attrs) - {'enabled'}:
            raise serializers.ValidationError('Una regla solo se puede pausar o activar; para cambiarla, borrala y creá otra.')
        if self.instance:
            return attrs
        if merged['trigger'] == T.TASK_MOVED:
            if not merged['column'] or merged['column'].board_id != board.pk:
                raise serializers.ValidationError({'column': 'Elegí una columna de este proyecto.'})
        else:
            attrs['column'] = None
        action = merged['action']
        keep = {
            A.NOTIFY: {'audience', 'user'}, A.ASSIGN: {'user'}, A.SET_PRIORITY: {'priority'},
            A.ADD_LABEL: {'label'}, A.SET_DUE: {'days'},
        }.get(action, set())
        if action == A.NOTIFY and merged['audience'] not in AutomationRule.Audience.values:
            raise serializers.ValidationError({'audience': 'Elegí a quién avisar.'})
        needs_user = action == A.ASSIGN or (action == A.NOTIFY and merged['audience'] == AutomationRule.Audience.USER)
        if needs_user and (not merged['user'] or board_role(merged['user'], board) is None):
            raise serializers.ValidationError({'user': 'Elegí una persona con acceso al proyecto.'})
        if action == A.SET_PRIORITY and merged['priority'] not in Priority.values:
            raise serializers.ValidationError({'priority': 'Elegí una prioridad.'})
        if action == A.ADD_LABEL and (not merged['label'] or merged['label'].board_id != board.pk):
            raise serializers.ValidationError({'label': 'Elegí una etiqueta de este proyecto.'})
        if action == A.SET_DUE and (merged['days'] is None or not 0 <= merged['days'] <= 365):
            raise serializers.ValidationError({'days': 'Indicá entre 0 y 365 días.'})
        # Limpiar lo que no usa esta acción.
        defaults = {'audience': '', 'user': None, 'label': None, 'priority': '', 'days': None}
        for f, empty in defaults.items():
            if f not in keep or (f == 'user' and not needs_user):
                attrs[f] = empty
        return attrs


class CustomFieldSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomField
        fields = ['id', 'name', 'kind', 'options', 'position']
        read_only_fields = ['id', 'position']

    def validate_name(self, value):
        value = ' '.join(value.split())
        if not value:
            raise serializers.ValidationError('Poné un nombre para el campo.')
        clash = CustomField.objects.filter(board=self.context['board'], name__iexact=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError('Ya hay un campo con ese nombre en el proyecto.')
        return value

    def validate_kind(self, value):
        if self.instance and value != self.instance.kind:
            raise serializers.ValidationError('El tipo de un campo no se puede cambiar.')
        return value

    def validate(self, attrs):
        import secrets

        kind = attrs.get('kind', getattr(self.instance, 'kind', None))
        if kind != CustomField.Kind.SELECT:
            attrs['options'] = []
            return attrs
        if 'options' not in attrs and self.instance:
            return attrs
        raw = attrs.get('options') or []
        if not isinstance(raw, list):
            raise serializers.ValidationError({'options': 'Lista de opciones inválida.'})
        known = {o['id'] for o in (self.instance.options if self.instance else [])}
        options, seen = [], set()
        for item in raw:
            label = ' '.join(str((item or {}).get('label', '') if isinstance(item, dict) else item).split())[:40]
            if not label:
                continue
            if label.lower() in seen:
                raise serializers.ValidationError({'options': f'La opción «{label}» está repetida.'})
            seen.add(label.lower())
            oid = item.get('id') if isinstance(item, dict) else None
            options.append({'id': oid if oid in known else secrets.token_hex(4), 'label': label})
        if not options:
            raise serializers.ValidationError({'options': 'Una lista necesita al menos una opción.'})
        if len(options) > CustomField.MAX_OPTIONS:
            raise serializers.ValidationError({'options': f'Hasta {CustomField.MAX_OPTIONS} opciones por campo.'})
        attrs['options'] = options
        return attrs


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'color', 'position']
        read_only_fields = ['id', 'position']

    def validate_name(self, value):
        value = ' '.join(value.split())
        if not value:
            raise serializers.ValidationError('Poné un nombre para la categoría.')
        clash = Category.objects.filter(board=self.context['board'], name__iexact=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError('Ya hay una categoría con ese nombre en el proyecto.')
        return value


class ChecklistItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChecklistItem
        fields = ['id', 'task', 'text', 'done', 'position']
        read_only_fields = ['id', 'task', 'position']

    def validate_text(self, value):
        value = ' '.join(value.split())
        if not value:
            raise serializers.ValidationError('Escribí el ítem.')
        return value


class TaskSerializer(serializers.ModelSerializer):
    assignees = UserPublicSerializer(many=True, read_only=True)
    assignee_ids = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), many=True, write_only=True, required=False, source='assignees'
    )
    column = serializers.PrimaryKeyRelatedField(queryset=Column.objects.all(), required=False)
    created_by = UserPublicSerializer(read_only=True)
    comments_count = serializers.IntegerField(read_only=True, default=0)
    checklist_total = serializers.IntegerField(read_only=True, default=0)
    checklist_done = serializers.IntegerField(read_only=True, default=0)
    subtasks_total = serializers.IntegerField(read_only=True, default=0)
    subtasks_done = serializers.IntegerField(read_only=True, default=0)
    attachments_count = serializers.IntegerField(read_only=True, default=0)
    # Campos personalizados: al escribir se mezclan con los actuales ({id: valor}; null borra).
    custom = serializers.JSONField(required=False)
    blocked_by = serializers.SerializerMethodField()
    category = serializers.PrimaryKeyRelatedField(queryset=Category.objects.all(), required=False, allow_null=True)
    labels = LabelSerializer(many=True, read_only=True)
    label_ids = serializers.PrimaryKeyRelatedField(
        queryset=Label.objects.all(), many=True, write_only=True, required=False, source='labels'
    )

    class Meta:
        model = Task
        fields = [
            'id', 'board', 'column', 'title', 'description', 'priority', 'start_date', 'due_date',
            'assignees', 'assignee_ids', 'position', 'created_by', 'repeat',
            'created_at', 'updated_at', 'completed_at', 'comments_count',
            'checklist_total', 'checklist_done', 'labels', 'label_ids',
            'parent', 'subtasks_total', 'subtasks_done', 'custom', 'blocked_by', 'category', 'attachments_count',
        ]
        read_only_fields = ['id', 'board', 'position', 'created_by', 'created_at', 'updated_at', 'completed_at', 'parent']

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('El título es obligatorio.')
        return value

    def validate_column(self, value):
        if self.instance is not None and value.pk != self.instance.column_id:
            raise serializers.ValidationError('Para cambiar de columna usá el endpoint /move/.')
        if value.board_id != self.context['board'].pk:
            raise serializers.ValidationError('La columna no pertenece a este tablero.')
        return value

    def validate(self, attrs):
        start = attrs.get('start_date', self.instance.start_date if self.instance else None)
        due = attrs.get('due_date', self.instance.due_date if self.instance else None)
        if start and due and start > due:
            raise serializers.ValidationError({'start_date': 'El inicio no puede ser posterior al vencimiento.'})
        return attrs

    def get_blocked_by(self, task):
        return [t.pk for t in task.blocked_by.all()]

    def _fields(self, board_id):
        cache = self.context.setdefault('custom_fields', {})
        if board_id not in cache:
            cache[board_id] = {str(f.pk): f for f in CustomField.objects.filter(board_id=board_id)}
        return cache[board_id]

    def validate_custom(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError('Formato inválido.')
        fields = self._fields(self.context['board'].pk)
        out = {}
        for key, raw in value.items():
            field = fields.get(str(key))
            if field is None:
                raise serializers.ValidationError('Ese campo no es de este proyecto.')
            try:
                out[str(key)] = clean_custom_value(field, raw)
            except ValueError as exc:
                raise serializers.ValidationError(f'{field.name}: {exc}') from exc
        return out

    def create(self, validated_data):
        validated_data['custom'] = {k: v for k, v in validated_data.get('custom', {}).items() if v is not None}
        return super().create(validated_data)

    def update(self, instance, validated_data):
        if 'custom' in validated_data:
            merged = dict(instance.custom or {})
            for key, value in validated_data.pop('custom').items():
                if value is None:
                    merged.pop(key, None)
                else:
                    merged[key] = value
            instance.custom = merged
            if not validated_data:
                instance.save(update_fields=['custom', 'updated_at'])
                return instance
        return super().update(instance, validated_data)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['custom'] = visible_custom(instance.custom, self._fields(instance.board_id))
        return data

    def validate_category(self, category):
        if category is not None and category.board_id != self.context['board'].pk:
            raise serializers.ValidationError('La categoría no pertenece a este proyecto.')
        return category

    def validate_label_ids(self, labels):
        board = self.context['board']
        if any(label.board_id != board.pk for label in labels):
            raise serializers.ValidationError('La etiqueta no pertenece a este proyecto.')
        return list({label.pk: label for label in labels}.values())

    def validate_assignee_ids(self, users):
        board = self.context['board']
        unique = list({u.pk: u for u in users}.values())
        for user in unique:
            if board_role(user, board) is None:
                raise serializers.ValidationError(
                    f'{user.full_name or user.email} no tiene acceso a este tablero.'
                )
        return unique


class TaskMoveSerializer(serializers.Serializer):
    column = serializers.PrimaryKeyRelatedField(queryset=Column.objects.all())
    position = serializers.IntegerField(min_value=0, required=False)

    def validate_column(self, value):
        if value.board_id != self.context['task'].board_id:
            raise serializers.ValidationError('La columna no pertenece a este tablero.')
        return value


class TaskSummarySerializer(TaskSerializer):
    """Para 'Mis tareas': agrega datos del tablero y la columna."""

    board_title = serializers.CharField(source='board.title', read_only=True)
    board_color = serializers.CharField(source='board.color', read_only=True)
    organization = serializers.IntegerField(source='board.organization_id', read_only=True)
    column_name = serializers.CharField(source='column.name', read_only=True)
    is_done = serializers.BooleanField(source='column.is_done', read_only=True)
    # Si quien pide puede editar la tarea (editor o más, proyecto no archivado): para ofrecer cambiar la fecha.
    can_edit = serializers.SerializerMethodField()
    # La organización está en solo lectura (pago vencido): no se puede completar ni editar.
    read_only = serializers.SerializerMethodField()
    parent_title = serializers.CharField(read_only=True, default=None)  # anotado en tasks_queryset

    class Meta(TaskSerializer.Meta):
        fields = TaskSerializer.Meta.fields + ['board_title', 'board_color', 'organization', 'column_name', 'is_done', 'can_edit', 'read_only', 'parent_title']

    def get_read_only(self, task):
        from workspaces import plans
        from workspaces.models import Organization

        states = self.context.setdefault('org_read_only', {})
        org_id = task.board.organization_id
        if org_id not in states:
            states[org_id] = plans.billing_state(Organization.objects.get(pk=org_id)) == plans.READ_ONLY
        return states[org_id]

    def get_can_edit(self, task):
        request = self.context.get('request')
        if request is None or task.board.archived_at is not None or self.get_read_only(task):
            return False
        cache = self.context.get('role_cache')
        if cache is None:
            cache = self.context['role_cache'] = RoleCache(request.user)
        return has_role(cache.role(task.board), BoardRole.EDITOR)


class CommentSerializer(serializers.ModelSerializer):
    author = UserPublicSerializer(read_only=True)
    mentions = UserPublicSerializer(many=True, read_only=True)
    mention_ids = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), many=True, write_only=True, required=False, source='mentions'
    )

    class Meta:
        model = Comment
        fields = ['id', 'task', 'author', 'text', 'mentions', 'mention_ids', 'created_at', 'updated_at']
        read_only_fields = ['id', 'task', 'author', 'created_at', 'updated_at']

    def validate_text(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('El comentario no puede estar vacío.')
        return value

    def validate(self, attrs):
        # Menciones válidas: personas con acceso al proyecto cuyo "@Nombre" está en el texto.
        # Las demás se descartan en silencio (el texto queda igual).
        if 'mentions' in attrs:
            task = self.instance.task if self.instance else self.context['view'].task
            text = attrs.get('text', self.instance.text if self.instance else '')
            attrs['mentions'] = [
                u for u in {u.pk: u for u in attrs['mentions']}.values()
                if board_role(u, task.board) is not None and f'@{u.full_name}' in text
            ]
        return attrs


class ActivitySerializer(serializers.ModelSerializer):
    actor = UserPublicSerializer(read_only=True)
    verb_display = serializers.CharField(source='get_verb_display', read_only=True)
    board_title = serializers.CharField(source='board.title', read_only=True)

    class Meta:
        model = Activity
        fields = ['id', 'board', 'board_title', 'actor', 'verb', 'verb_display', 'task', 'data', 'created_at']
        read_only_fields = fields


class AccessPreviewSerializer(serializers.Serializer):
    """Cambio de acceso a simular antes de confirmarlo (D18)."""

    visibility = serializers.ChoiceField(choices=Board.Visibility.choices, required=False)
    remove_user_ids = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)
