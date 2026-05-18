import uuid


class RequestIDMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = request.headers.get('X-Request-ID') or str(uuid.uuid4())
        request.request_id = request_id
        response = self.get_response(request)
        response['X-Request-ID'] = request_id
        return response


from django.http import JsonResponse


class ApiCorsMiddleware:
    """
    Development-safe CORS fallback for API routes.
    This guarantees Angular preflight requests receive CORS headers.
    """

    allowed_origins = {
        'http://localhost:4200',
        'http://127.0.0.1:4200',
        'http://192.168.100.183:4200',
    }

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get('Origin')

        if request.path.startswith('/api/') and request.method == 'OPTIONS':
            response = JsonResponse({'detail': 'CORS preflight OK'}, status=200)
        else:
            response = self.get_response(request)

        if request.path.startswith('/api/') and origin in self.allowed_origins:
            response['Access-Control-Allow-Origin'] = origin
            response['Access-Control-Allow-Credentials'] = 'true'
            response['Access-Control-Allow-Methods'] = 'DELETE, GET, OPTIONS, PATCH, POST, PUT'
            response['Access-Control-Allow-Headers'] = (
                'accept, accept-encoding, authorization, content-type, dnt, '
                'origin, user-agent, x-csrftoken, x-requested-with, x-request-id'
            )
            response['Vary'] = 'Origin'

        return response