from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from rest_framework import serializers

from apps.analytics.kpi.models import PropertyDailyMetric
from apps.analytics.metrics.models import MetricsData
from apps.core.security.models import SecurityEvent
from apps.dataops.files.models import (
    ExpectedFileDefinition, FileDownloadHistory, FileEventLog, FileRecord,
    IngestionJob, LoadResult, SourceSystem, ValidationResult,
)
from apps.notifications.announcements.models import Announcement, AnnouncementAcknowledgement
from apps.notifications.inbox.models import Notification
from apps.powerbi.embedded.models import PowerBIReport, PropertyReportGroupSubscription, ReportGroup, ReportViewAuditLog
from apps.properties.core.models import Organization, Property
from apps.usermanagement.profiles.models import Profile
from apps.usermanagement.users.models import UserPropertyAccess

User = get_user_model()


class GroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = Group
        fields = ['id', 'name']


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ['id', 'codename', 'name', 'content_type']


class UserSerializer(serializers.ModelSerializer):
    groups = GroupSerializer(many=True, read_only=True)
    property_ids = serializers.PrimaryKeyRelatedField(source='property_assignments', many=True, read_only=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'display_name', 'phone_number', 'job_title', 'is_active', 'is_staff', 'groups', 'preferences', 'property_ids', 'date_joined', 'last_login']
        read_only_fields = ['id', 'is_staff', 'date_joined', 'last_login']


class UserCreateUpdateSerializer(UserSerializer):
    """
    Same rules as the web form: `role` is one of the actor's assignable roles (never
    superuser) and `properties` are limited to the actor's own properties; Owners and Admins
    must give at least one property when creating a user.
    """

    password = serializers.CharField(write_only=True, required=False, min_length=8)
    role = serializers.ChoiceField(write_only=True, required=False, choices=[])
    properties = serializers.PrimaryKeyRelatedField(write_only=True, required=False, many=True, queryset=Property.objects.none())

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ['password', 'role', 'properties']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.core.common.access import assignable_role_names, get_accessible_properties

        actor = self._actor
        self.fields['role'].choices = assignable_role_names(actor)
        self.fields['properties'].child_relation.queryset = get_accessible_properties(actor)

    @property
    def _actor(self):
        request = self.context.get('request')
        return getattr(request, 'user', None)

    def validate(self, attrs):
        from apps.core.common.access import user_is_site_owner

        if self.instance is None and not user_is_site_owner(self._actor):
            if not attrs.get('role'):
                raise serializers.ValidationError({'role': 'A role is required.'})
            if not attrs.get('properties'):
                raise serializers.ValidationError({'properties': 'Assign at least one of your properties.'})
        return attrs

    def _sync_access(self, user, role, properties):
        from apps.usermanagement.users.services import sync_user_properties, sync_user_role

        if role is not None:
            sync_user_role(user, role)
        if properties is not None:
            sync_user_properties(user, properties, assigned_by=self._actor)

    def create(self, validated_data):
        password = validated_data.pop('password', None)
        role = validated_data.pop('role', None)
        properties = validated_data.pop('properties', None)
        user = User(**validated_data)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save()
        self._sync_access(user, role, properties)
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        role = validated_data.pop('role', None)
        properties = validated_data.pop('properties', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        self._sync_access(instance, role, properties)
        return instance


class SelfUserUpdateSerializer(serializers.ModelSerializer):
    """What users may change on their own record (no status, role or e-mail changes)."""

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'display_name', 'phone_number', 'job_title', 'preferences']


class ProfileSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)

    class Meta:
        model = Profile
        fields = ['id', 'user', 'avatar', 'timezone', 'theme_preference', 'locale', 'bio', 'receive_email_notifications', 'receive_product_announcements', 'created_at', 'updated_at']


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ['id', 'name', 'slug', 'description', 'is_active', 'code', 'business_type', 'headquarters_city', 'headquarters_country', 'created_at', 'updated_at']


class PropertySerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source='organization.name', read_only=True)

    class Meta:
        model = Property
        fields = ['id', 'organization', 'organization_name', 'name', 'slug', 'code', 'resort', 'property_type', 'city', 'country', 'currency', 'timezone', 'total_rooms', 'is_active', 'created_at', 'updated_at']


class UserPropertyAccessSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source='user.email', read_only=True)
    property_name = serializers.CharField(source='property.name', read_only=True)

    class Meta:
        model = UserPropertyAccess
        fields = ['id', 'user', 'user_email', 'property', 'property_name', 'is_primary', 'is_active', 'assigned_by', 'notes', 'created_at', 'updated_at']


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'recipient', 'title', 'message', 'level', 'link_url', 'read_at', 'created_at', 'updated_at']
        read_only_fields = ['recipient']


class AnnouncementSerializer(serializers.ModelSerializer):
    properties = serializers.PrimaryKeyRelatedField(many=True, read_only=True)

    class Meta:
        model = Announcement
        fields = ['id', 'title', 'body', 'level', 'is_published', 'starts_at', 'ends_at', 'target_roles', 'properties', 'is_active', 'created_by', 'updated_by', 'created_at', 'updated_at']
        read_only_fields = ['created_by', 'updated_by']


class AnnouncementAcknowledgementSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnnouncementAcknowledgement
        fields = ['id', 'announcement', 'user', 'read_at', 'dismissed_at', 'created_at', 'updated_at']
        read_only_fields = ['user']


class ReportGroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportGroup
        fields = ['id', 'name', 'slug', 'description', 'icon', 'color', 'category', 'visibility_flags', 'is_active', 'sort_order', 'created_at', 'updated_at']


class PropertyReportGroupSubscriptionSerializer(serializers.ModelSerializer):
    property_name = serializers.CharField(source='property.name', read_only=True)
    report_group_name = serializers.CharField(source='report_group.name', read_only=True)

    class Meta:
        model = PropertyReportGroupSubscription
        fields = ['id', 'property', 'property_name', 'report_group', 'report_group_name', 'starts_on', 'ends_on', 'notes', 'is_active', 'created_at', 'updated_at']


class PowerBIReportSerializer(serializers.ModelSerializer):
    report_group_name = serializers.CharField(source='report_group.name', read_only=True)

    class Meta:
        model = PowerBIReport
        fields = ['id', 'report_group', 'report_group_name', 'name', 'slug', 'description', 'powerbi_report_id', 'workspace_id', 'dataset_id', 'embed_url', 'thumbnail_url', 'allowed_roles', 'feature_flag', 'last_synced_at', 'is_active', 'sort_order', 'created_at', 'updated_at']
        extra_kwargs = {'embed_url': {'write_only': True}}


class ReportViewAuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportViewAuditLog
        fields = ['id', 'report', 'user', 'property', 'success', 'detail', 'ip_address', 'user_agent', 'created_at', 'updated_at']
        read_only_fields = fields


class SourceSystemSerializer(serializers.ModelSerializer):
    class Meta:
        model = SourceSystem
        fields = ['id', 'name', 'slug', 'description', 'connection_type', 'is_active', 'created_at', 'updated_at']


class ExpectedFileDefinitionSerializer(serializers.ModelSerializer):
    property_name = serializers.CharField(source='property.name', read_only=True)
    source_system_name = serializers.CharField(source='source_system.name', read_only=True)

    class Meta:
        model = ExpectedFileDefinition
        fields = ['id', 'property', 'property_name', 'source_system', 'source_system_name', 'code', 'name', 'file_type', 'expected_pattern', 'frequency', 'destination_table', 'expected_by_hour', 'is_critical', 'is_active', 'created_at', 'updated_at']


class FileRecordSerializer(serializers.ModelSerializer):
    property_name = serializers.CharField(source='property.name', read_only=True)
    source_system_name = serializers.CharField(source='source_system.name', read_only=True)

    class Meta:
        model = FileRecord
        fields = ['id', 'property', 'property_name', 'source_system', 'source_system_name', 'expected_definition', 'file_name', 'file_type', 'status', 'expected_for_date', 'source_reference', 'checksum', 'size_bytes', 'storage_path', 'uploaded_by', 'retrieved_by', 'received_at', 'validated_at', 'processing_started_at', 'loaded_at', 'failed_at', 'archived_at', 'notes', 'metadata', 'is_active', 'created_at', 'updated_at']


class IngestionJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = IngestionJob
        fields = ['id', 'file_record', 'job_reference', 'status', 'started_at', 'finished_at', 'destination_table', 'processing_duration_seconds', 'transformation_summary', 'error_message', 'created_at', 'updated_at']


class ValidationResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = ValidationResult
        fields = ['id', 'file_record', 'is_valid', 'warning_count', 'error_count', 'summary', 'details', 'created_at', 'updated_at']


class LoadResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoadResult
        fields = ['id', 'file_record', 'status', 'destination_table', 'row_count', 'inserted_records', 'updated_records', 'rejected_records', 'duplicate_records', 'summary', 'created_at', 'updated_at']


class FileEventLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = FileEventLog
        fields = ['id', 'file_record', 'event_type', 'status_from', 'status_to', 'message', 'actor_user', 'actor_type', 'payload', 'created_at', 'updated_at']
        read_only_fields = fields


class FileDownloadHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = FileDownloadHistory
        fields = ['id', 'file_record', 'user', 'property', 'reason', 'source_workflow', 'ip_address', 'created_at', 'updated_at']
        read_only_fields = fields


class PropertyDailyMetricSerializer(serializers.ModelSerializer):
    property_name = serializers.CharField(source='property.name', read_only=True)

    class Meta:
        model = PropertyDailyMetric
        fields = ['id', 'property', 'property_name', 'metric_date', 'available_rooms', 'rooms_sold', 'room_revenue', 'total_revenue', 'revenue_goal', 'occupancy_goal', 'created_at', 'updated_at']


class MetricsDataSerializer(serializers.ModelSerializer):
    class Meta:
        model = MetricsData
        exclude = ['id']


class SecurityEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = SecurityEvent
        fields = ['id', 'category', 'event_type', 'severity', 'user', 'property', 'object_repr', 'ip_address', 'details', 'created_at', 'updated_at']
        read_only_fields = fields
