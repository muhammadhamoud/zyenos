from django.contrib.auth import authenticate, get_user_model, login, logout
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework import filters, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from apps.analytics.kpi.models import PropertyDailyMetric
from apps.analytics.metrics.models import MetricsData
from apps.core.security.models import SecurityEvent
from apps.dataops.files.models import ExpectedFileDefinition, FileRecord, SourceSystem
from apps.notifications.announcements.models import Announcement, AnnouncementAcknowledgement
from apps.notifications.inbox.models import Notification
from apps.powerbi.embedded.models import PowerBIReport, ReportGroup
from apps.properties.core.models import Organization, Property
from apps.usermanagement.profiles.models import Profile
from apps.usermanagement.users.models import UserPropertyAccess
from apps.api.permissions import HasPropertyAccess, IsAdminOrReadOnly, IsSelfOrStaff
from apps.api.selectors.common import for_user_properties
from apps.api.services.search import SearchService
from .serializers import *

User = get_user_model()


class BaseModelViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsAdminOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    ordering = ['id']


class LoginAPIView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        username = request.data.get('email') or request.data.get('username')
        password = request.data.get('password')
        user = authenticate(request, username=username, password=password)
        if not user:
            return Response({'detail': 'Invalid credentials'}, status=status.HTTP_401_UNAUTHORIZED)
        login(request, user)
        refresh = RefreshToken.for_user(user)
        return Response({'user': UserSerializer(user).data, 'access': str(refresh.access_token), 'refresh': str(refresh)})


class LogoutAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response({'detail': 'Logged out'})


class MeAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class UserViewSet(BaseModelViewSet):
    queryset = User.objects.prefetch_related('groups', 'user_permissions', 'property_assignments').all()
    serializer_class = UserSerializer
    search_fields = ['email', 'username', 'first_name', 'last_name', 'display_name', 'job_title']
    ordering_fields = ['email', 'date_joined', 'last_login']
    permission_classes = [IsAuthenticated, IsSelfOrStaff]

    def get_serializer_class(self):
        return UserCreateUpdateSerializer if self.action in ['create', 'update', 'partial_update'] else UserSerializer

    def get_queryset(self):
        if self.request.user.is_staff:
            return self.queryset
        return self.queryset.filter(id=self.request.user.id)


class ProfileViewSet(BaseModelViewSet):
    queryset = Profile.objects.select_related('user').all()
    serializer_class = ProfileSerializer
    search_fields = ['user__email', 'user__display_name', 'locale', 'timezone']

    def get_queryset(self):
        if self.request.user.is_staff:
            return self.queryset
        return self.queryset.filter(user=self.request.user)


class OrganizationViewSet(BaseModelViewSet):
    queryset = Organization.objects.all()
    serializer_class = OrganizationSerializer
    search_fields = ['name', 'code', 'headquarters_city', 'headquarters_country']
    ordering_fields = ['name', 'code', 'created_at']


class PropertyViewSet(BaseModelViewSet):
    queryset = Property.objects.select_related('organization').all()
    serializer_class = PropertySerializer
    search_fields = ['name', 'code', 'resort', 'city', 'country', 'organization__name']
    ordering_fields = ['name', 'code', 'city', 'country', 'total_rooms']

    def get_queryset(self):
        
        if self.request.user.is_staff or self.request.user.is_superuser:
            return self.queryset
        property_ids = self.request.user.property_assignments.filter(is_active=True).values_list('property_id', flat=True)
        return self.queryset.filter(id__in=property_ids)


class UserPropertyAccessViewSet(BaseModelViewSet):
    queryset = UserPropertyAccess.objects.select_related('user', 'property', 'assigned_by').all()
    serializer_class = UserPropertyAccessSerializer
    search_fields = ['user__email', 'property__name', 'notes']
    permission_classes = [IsAuthenticated, IsAdminUser]


class NotificationViewSet(BaseModelViewSet):
    serializer_class = NotificationSerializer
    search_fields = ['title', 'message']
    ordering_fields = ['created_at', 'read_at']

    def get_queryset(self):
        qs = Notification.objects.select_related('recipient').all()
        if self.request.user.is_staff and self.request.query_params.get('all') == 'true':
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
    queryset = Announcement.objects.prefetch_related('properties').all()
    serializer_class = AnnouncementSerializer
    search_fields = ['title', 'body', 'target_roles']
    ordering_fields = ['created_at', 'starts_at', 'ends_at']

    def get_queryset(self):
        qs = self.queryset
        if self.request.query_params.get('published') == 'true':
            qs = qs.published()
        return qs

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    @action(detail=True, methods=['post'])
    def dismiss(self, request, pk=None):
        obj, _ = AnnouncementAcknowledgement.objects.get_or_create(announcement=self.get_object(), user=request.user)
        obj.dismissed_at = timezone.now()
        obj.save(update_fields=['dismissed_at', 'updated_at'])
        return Response(AnnouncementAcknowledgementSerializer(obj).data)


class ReportGroupViewSet(BaseModelViewSet):
    queryset = ReportGroup.objects.prefetch_related('reports').all()
    serializer_class = ReportGroupSerializer
    search_fields = ['name', 'description', 'category']
    ordering_fields = ['sort_order', 'name']


class PowerBIReportViewSet(BaseModelViewSet):
    queryset = PowerBIReport.objects.select_related('report_group').all()
    serializer_class = PowerBIReportSerializer
    search_fields = ['name', 'description', 'allowed_roles', 'feature_flag']
    ordering_fields = ['sort_order', 'name', 'last_synced_at']

    @action(detail=True, methods=['post'])
    def audit_view(self, request, pk=None):
        report = self.get_object()
        ReportViewAuditLog.objects.create(
            report=report,
            user=request.user,
            property_id=request.data.get('property'),
            success=bool(request.data.get('success', True)),
            detail=request.data.get('detail', ''),
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:255],
        )
        return Response({'detail': 'View audit recorded'})


class SourceSystemViewSet(BaseModelViewSet):
    queryset = SourceSystem.objects.all()
    serializer_class = SourceSystemSerializer
    search_fields = ['name', 'slug', 'connection_type']


class ExpectedFileDefinitionViewSet(BaseModelViewSet):
    queryset = ExpectedFileDefinition.objects.select_related('property', 'source_system').all()
    serializer_class = ExpectedFileDefinitionSerializer
    search_fields = ['code', 'name', 'file_type', 'expected_pattern', 'destination_table', 'property__name', 'source_system__name']

    def get_queryset(self):
        return for_user_properties(self.queryset, self.request.user)


class FileRecordViewSet(BaseModelViewSet):
    queryset = FileRecord.objects.select_related('property', 'source_system', 'expected_definition', 'uploaded_by', 'retrieved_by').prefetch_related('event_logs').all()
    serializer_class = FileRecordSerializer
    search_fields = ['file_name', 'file_type', 'status', 'source_reference', 'notes', 'property__name', 'source_system__name']
    ordering_fields = ['created_at', 'expected_for_date', 'received_at', 'loaded_at', 'status', 'size_bytes']
    permission_classes = [IsAuthenticated, IsAdminOrReadOnly, HasPropertyAccess]

    def get_queryset(self):
        qs = for_user_properties(self.queryset, self.request.user)
        status_param = self.request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)
        return qs


class PropertyDailyMetricViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = PropertyDailyMetricSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['property__name', 'property__code']
    ordering_fields = ['metric_date', 'property__name', 'room_revenue', 'total_revenue']

    def get_queryset(self):
        qs = PropertyDailyMetric.objects.select_related('property').all()
        qs = for_user_properties(qs, self.request.user)
        start = self.request.query_params.get('start')
        end = self.request.query_params.get('end')
        if start:
            qs = qs.filter(metric_date__gte=start)
        if end:
            qs = qs.filter(metric_date__lte=end)
        return qs


class MetricsDataViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = MetricsData.objects.all()
    serializer_class = MetricsDataSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ['property_id', 'reservation_date']


class DashboardSummaryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        properties = Property.objects.filter(is_active=True).count()
        files_qs = for_user_properties(FileRecord.objects.all(), request.user)
        unread = Notification.objects.filter(recipient=request.user, read_at__isnull=True).count()
        metrics = for_user_properties(PropertyDailyMetric.objects.all(), request.user).aggregate(
            rooms_sold=Sum('rooms_sold'), total_revenue=Sum('total_revenue'), room_revenue=Sum('room_revenue')
        )
        return Response({
            'properties': properties,
            'files_by_status': list(files_qs.values('status').annotate(count=Count('id')).order_by('status')),
            'unread_notifications': unread,
            'metrics': metrics,
        })


class SearchAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        query = request.query_params.get('q', '')
        limit = int(request.query_params.get('limit', 10))
        return Response({'query': query, 'results': SearchService().autocomplete(query, request.user, limit)})


class SettingsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            'app_name': 'Zyenos',
            'default_locale': 'en',
            'supported_locales': ['en', 'ar'],
            'rtl_locales': ['ar'],
            'analytics': {'google_analytics_measurement_id': getattr(__import__('django.conf').conf.settings, 'GOOGLE_ANALYTICS_MEASUREMENT_ID', '')},
        })
