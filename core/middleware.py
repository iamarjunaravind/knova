class NoIndexRobotsMiddleware:
    """
    Allows search engines to index only the homepage ('/') while preventing
    indexing, archiving, or showing any other route in search results.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path == '/':
            response['X-Robots-Tag'] = 'index, follow'
        elif request.path in ('/robots.txt', '/sitemap.xml'):
            response.headers.pop('X-Robots-Tag', None)
        else:
            response['X-Robots-Tag'] = 'noindex, nofollow, noarchive, nosnippet, noimageindex'
        return response

