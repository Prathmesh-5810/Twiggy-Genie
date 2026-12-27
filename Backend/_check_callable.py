import mcp_server


class Ctx:
    def __init__(self, token):
        self.headers = {"authorization": "Bearer " + token}


names = ["search_restaurants", "get_menu", "add_to_cart", "view_cart",
         "preview_order", "place_order", "track_order", "cancel_order"]
print("tools importable:", [n for n in names if hasattr(mcp_server, n)])
print("preview_order callable:", callable(mcp_server.preview_order))
