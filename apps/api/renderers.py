from rest_framework.renderers import JSONRenderer


class StandardJSONRenderer(JSONRenderer):
    """Wrap successful API responses in a stable envelope for web/mobile clients."""

    def render(self, data, accepted_media_type=None, renderer_context=None):
        response = renderer_context.get('response') if renderer_context else None
        if response is not None and isinstance(data, dict) and {'success', 'data', 'errors'} <= set(data.keys()):
            return super().render(data, accepted_media_type, renderer_context)
        if response is not None and response.exception:
            payload = {'success': False, 'data': None, 'errors': data}
        else:
            payload = {'success': True, 'data': data, 'errors': []}
        return super().render(payload, accepted_media_type, renderer_context)
