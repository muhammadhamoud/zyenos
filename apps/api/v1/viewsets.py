"""
API v1. Authorisation mirrors the web UI: roles come from Django groups (Owner, Admin, Manager, ...)
and every property-scoped queryset is limited to the caller's accessible properties.
"""

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework import filters, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.analytics.kpi.models import PropertyDailyMetric
from apps.analytics.metrics.models import MetricsData
from apps.analytics.metrics.services.metrics_reader import metrics_source_available
from apps.api.permissions import CanManageUsersOrSelf, HasPropertyAccess, IsAdminOrReadOnly, IsPlatformAdmin
from apps.api.services.search import SearchService
from apps.core.common.access import (
    can_manage_users,
    filter_queryset_for_user,
    get_accessible_properties,
    get_user_property_ids,
    user_is_site_owner,
)
from apps.core.common.http import parse_int
from apps.dataops.files.models import ExpectedFileDefinition, FileRecord, SourceSystem
from apps.notifications.announcements.models import Announcement, AnnouncementAcknowledgement
from apps.notifications.inbox.models import Notification
from apps.powerbi.embedded.models import ReportViewAuditLog
from apps.powerbi.embedded.selectors import get_accessible_report_groups, get_accessible_reports
from apps.properties.core.models import Organization
from apps.usermanagement.profiles.models import Profile
from apps.usermanagement.users import throttle as login_throttle
from apps.usermanagement.users.models import UserPropertyAccess
from apps.usermanagement.users.selectors import get_manageable_users

from .serializers import (
    AnnouncementAcknowledgementSerializer,
    AnnouncementSerializer,
    ExpectedFileDefinitionSerializer,
    FileRecordSerializer,
    MetricsDataSerializer,
    NotificationSerializer,
    OrganizationSerializer,
    PowerBIReportSerializer,
    ProfileSerializer,
    PropertyDailyMetricSerializer,
    PropertySerializer,
    ReportGroupSerializer,
    SelfUserUpdateSerializer,
    SourceSystemSerializer,
    UserCreateUpdateSerializer,
    UserPropertyAccessSerializer,
    UserSerializer,
)

User = get_user_model()


class BaseModelViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsAdminOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    ordering = ['id']


# --------------------------------------------------------------------------- auth
class LoginAPIView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        username = request.data.get('email') or request.data.get('username') or ''
        if login_throttle.is_locked_out(request, username):
            return Response({'detail': 'Too many failed sign-in attempts. Try again later.'}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        user = authenticate(request, username=username, password=request.data.get('password'))
        if not user:
            login_throttle.register_failure(request, username)
            return Response({'detail': 'Invalid credentials'}, status=status.HTTP_401_UNAUTHORIZED)
        login_throttle.reset_failures(request, username)
        refresh = RefreshToken.for_user(user)
        return Response({'user': UserSerializer(user).data, 'access': str(refresh.access_token), 'refresh': str(refresh)})


class LogoutAPIView(APIView):
    """Blacklists the refresh token so it cannot mint new access tokens."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            RefreshToken(request.data.get('refresh', '')).blacklist()
        except TokenError:
            return Response({'detail': 'Invalid refresh token.'}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'detail': 'Logged out'})


class MeAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


# --------------------------------------------------------------------------- users & properties
class UserViewSet(BaseModelViewSet):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated, CanManageUsersOrSelf]
    search_fields = ['email', 'username', 'first_name', 'last_name', 'display_name', 'job_title']
    ordering_fields = ['email', 'date_joined', 'last_login']

    def get_queryset(self):
        user = self.request.user
        if can_manage_users(user):
            managed = get_manageable_users(user).values('pk')
            return User.objects.filter(Q(pk__in=managed) | Q(pk=user.pk)).prefetch_related('groups', 'property_assignments')
        return User.objects.filter(pk=user.pk)

    def _is_own_record(self):
        return str(self.kwargs.get('pk')) == str(self.request.user.pk)

    def get_serializer_class(self):
        if self.action in {'create', 'update', 'partial_update'}:
            # Nobody changes their own role or properties: your own record gets the self serializer.
            if can_manage_users(self.request.user) and not self._is_own_record():
                return UserCreateUpdateSerializer
            return SelfUserUpdateSerializer
        return UserSerializer

    def perform_destroy(self, instance):
        if instance.pk == self.request.user.pk:
            raise PermissionDenied('You cannot delete your own account.')
        instance.delete()


class ProfileViewSet(BaseModelViewSet):
    serializer_class = ProfileSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'patch', 'put', 'head', 'options']
    search_fields = ['user__email', 'user__display_name', 'locale', 'timezone']

    def get_queryset(self):
        qs = Profile.objects.select_related('user')
        return qs if user_is_site_owner(self.request.user) else qs.filter(user=self.request.user)


class OrganizationViewSet(BaseModelViewSet):
    serializer_class = OrganizationSerializer
    search_fields = ['name', 'code', 'headquarters_city', 'headquarters_country']
    ordering_fields = ['name', 'code', 'created_at']

    def get_queryset(self):
        if user_is_site_owner(self.request.user):
            return Organization.objects.all()
        return Organization.objects.filter(properties__in=get_accessible_properties(self.request.user)).distinct()


class PropertyViewSet(BaseModelViewSet):
    serializer_class = PropertySerializer
    search_fields = ['name', 'code', 'resort', 'city', 'country', 'organization__name']
    ordering_fields = ['name', 'code', 'city', 'country', 'total_rooms']

    def get_queryset(self):
        return get_accessible_properties(self.request.user)


class UserPropertyAccessViewSet(BaseModelViewSet):
    queryset = UserPropertyAccess.objects.select_related('user', 'property', 'assigned_by')
    serializer_class = UserPropertyAccessSerializer
    search_fields = ['user__email', 'property__name', 'notes']
    permission_classes = [IsAuthenticated, IsPlatformAdmin]


# --------------------------------------------------------------------------- notifications
class NotificationViewSet(BaseModelViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]
    search_fields = ['title', 'message']
    ordering_fields = ['created_at', 'read_at']

    def get_queryset(self):
        qs = Notification.objects.select_related('recipient')
        if user_is_site_owner(self.request.user) and self.request.query_params.get('all') == 'true':
            return qs
        return qs.filter(recipient=self.request.user)

    def perform_create(self, serializer):
        serializer.save(recipient=self.request.user)

    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        notification.read_at = timezone.now()
        notification.save(update_fields=['read_at'])
        return Response(NotificationSerializer(notification).data)

    @action(detail=False, methods=['post'])
    def mark_all_read(self, request):
        count = self.get_queryset().filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response({'updated': count})


class AnnouncementViewSet(BaseModelViewSet):
    serializer_class = AnnouncementSerializer
    search_fields = ['title', 'body', 'target_roles']
    ordering_fields = ['created_at', 'starts_at', 'ends_at']

    def get_queryset(self):
        if user_is_site_owner(self.request.user):
            return Announcement.objects.prefetch_related('properties')
        return Announcement.objects.visible_to(self.request.user).prefetch_related('properties')

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def dismiss(self, request, pk=None):
        ack, _ = AnnouncementAcknowledgement.objects.get_or_create(announcement=self.get_object(), user=request.user)
        ack.dismissed_at = timezone.now()
        ack.save(update_fields=['dismissed_at', 'updated_at'])
        return Response(AnnouncementAcknowledgementSerializer(ack).data)


# --------------------------------------------------------------------------- Power BI
class ReportGroupViewSet(BaseModelViewSet):
    serializer_class = ReportGroupSerializer
    search_fields = ['name', 'description', 'category']
    ordering_fields = ['sort_order', 'name']

    def get_queryset(self):
        return get_accessible_report_groups(self.request.user)


class PowerBIReportViewSet(BaseModelViewSet):
    serializer_class = PowerBIReportSerializer
    search_fields = ['name', 'description', 'allowed_roles', 'feature_flag']
    ordering_fields = ['sort_order', 'name', 'last_synced_at']

    def get_queryset(self):
        return get_accessible_reports(self.request.user)

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def audit_view(self, request, pk=None):
        report = self.get_object()
        property_id = parse_int(request.data.get('property'))
        if property_id is not None and property_id not in get_user_property_ids(request.user):
            raise ValidationError({'property': 'Unknown property.'})
        ReportViewAuditLog.objects.create(
            report=report,
            user=request.user,
            property_id=property_id,
            success=bool(request.data.get('success', True)),
            detail=str(request.data.get('detail', ''))[:255],
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:255],
        )
        return Response({'detail': 'View audit recorded'})


# --------------------------------------------------------------------------- DataOps
class SourceSystemViewSet(BaseModelViewSet):
    queryset = SourceSystem.objects.all()
    serializer_class = SourceSystemSerializer
    search_fields = ['name', 'slug', 'connection_type']


class ExpectedFileDefinitionViewSet(BaseModelViewSet):
    serializer_class = ExpectedFileDefinitionSerializer
    permission_classes = [IsAuthenticated, IsAdminOrReadOnly, HasPropertyAccess]
    search_fields = ['code', 'name', 'file_type', 'expected_pattern', 'destination_table', 'property__name', 'source_system__name']

    def get_queryset(self):
        return filter_queryset_for_user(ExpectedFileDefinition.objects.select_related('property', 'source_system'), self.request.user)


class FileRecordViewSet(BaseModelViewSet):
    serializer_class = FileRecordSerializer
    permission_classes = [IsAuthenticated, IsAdminOrReadOnly, HasPropertyAccess]
    search_fields = ['file_name', 'file_type', 'status', 'source_reference', 'notes', 'property__name', 'source_system__name']
    ordering_fields = ['created_at', 'expected_for_date', 'received_at', 'loaded_at', 'status', 'size_bytes']

    def get_queryset(self):
        qs = filter_queryset_for_user(
            FileRecord.objects.select_related('property', 'source_system', 'expected_definition', 'uploaded_by', 'retrieved_by'),
            self.request.user,
        )
        status_param = self.request.query_params.get('status')
        return qs.filter(status=status_param) if status_param else qs


# --------------------------------------------------------------------------- analytics
class PropertyDailyMetricViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = PropertyDailyMetricSerializer
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['property__name', 'property__code']
    ordering_fields = ['metric_date', 'property__name', 'room_revenue', 'total_revenue']

    def get_queryset(self):
        qs = filter_queryset_for_user(PropertyDailyMetric.objects.select_related('property'), self.request.user)
        if start := self.request.query_params.get('start'):
            qs = qs.filter(metric_date__gte=start)
        if end := self.request.query_params.get('end'):
            qs = qs.filter(metric_date__lte=end)
        return qs


class MetricsDataViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = MetricsDataSerializer
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ['property_id', 'reservation_date']
    ordering = ['property_id', 'reservation_date']

    def get_queryset(self):
        if not metrics_source_available():
            return MetricsData.objects.none()
        return MetricsData.objects.filter(property_id__in=get_user_property_ids(self.request.user))


class DashboardSummaryAPIView(APIView):
    def get(self, request):
        files_qs = filter_queryset_for_user(FileRecord.objects.all(), request.user)
        metrics = filter_queryset_for_user(PropertyDailyMetric.objects.all(), request.user).aggregate(
            rooms_sold=Sum('rooms_sold'), total_revenue=Sum('total_revenue'), room_revenue=Sum('room_revenue')
        )
        return Response({
            'properties': len(get_user_property_ids(request.user)),
            'files_by_status': list(files_qs.values('status').annotate(count=Count('id')).order_by('status')),
            'unread_notifications': Notification.objects.filter(recipient=request.user, read_at__isnull=True).count(),
            'metrics': metrics,
        })


class SearchAPIView(APIView):
    MAX_LIMIT = 50

    def get(self, request):
        query = request.query_params.get('q', '').strip()
        limit = min(max(parse_int(request.query_params.get('limit'), 10), 1), self.MAX_LIMIT)
        return Response({'query': query, 'results': SearchService().autocomplete(query, request.user, limit)})


class SettingsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            'app_name': __import__('apps.core.siteinfo.services', fromlist=['x']).get_site_info().site_name,
            'default_locale': 'en',
            'supported_locales': ['en', 'ar'],
            'rtl_locales': ['ar'],
        })
