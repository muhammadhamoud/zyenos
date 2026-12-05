from django.db import models

from apps.settings.mappings.models.base import MappingCategoryBase, MappingGroupBase, SourceMappingBase, StandardCodeBase


class RoomTypeGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_room_types_groups'
        verbose_name = 'Room Type group'


class RoomTypeCategory(MappingCategoryBase):
    group = models.ForeignKey(RoomTypeGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingCategoryBase.Meta):
        db_table = 'settings_room_types_categories'
        verbose_name = 'Room Type category'
        verbose_name_plural = 'Room Type categories'


class RoomTypeMapping(StandardCodeBase):
    category = models.ForeignKey(RoomTypeCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_room_types_mappings'
        verbose_name = 'Room Type mapping'


class RoomTypeDetail(SourceMappingBase):
    mapping = models.ForeignKey(RoomTypeMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')
    # Opera ROOM_CATEGORY attributes: reservations carry the numeric room_category id,
    # users work with the label (stored as `code`).
    room_category = models.PositiveIntegerField(null=True, blank=True, db_index=True)
    room_class = models.CharField(max_length=120, null=True, blank=True)
    number_of_rooms = models.PositiveIntegerField(null=True, blank=True)

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_room_type_details'
        verbose_name = 'Room Type detail'
