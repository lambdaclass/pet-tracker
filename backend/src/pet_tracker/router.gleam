import gleam/http.{Delete, Get, Post}
import pet_tracker/handlers/alerts
import pet_tracker/handlers/devices
import pet_tracker/handlers/health
import pet_tracker/handlers/safe_zones
import pet_tracker/handlers/telemetry
import pet_tracker/web.{type Context}
import wisp.{type Request, type Response}

pub fn handle_request(request: Request, context: Context) -> Response {
  use request <- web.middleware(request)

  case wisp.path_segments(request), request.method {
    ["health"], Get -> health.show(context)
    ["health"], _ -> web.method_not_allowed([Get])

    ["api", "v1", "devices"], Get -> devices.list(context)
    ["api", "v1", "devices"], Post -> devices.create(request, context)
    ["api", "v1", "devices"], _ -> web.method_not_allowed([Get, Post])

    ["api", "v1", "devices", id], Get -> devices.show(context, id)
    ["api", "v1", "devices", id], Delete -> devices.delete(context, id)
    ["api", "v1", "devices", _], _ -> web.method_not_allowed([Get, Delete])

    ["api", "v1", "devices", id, "safe-zones"], Get ->
      safe_zones.list(context, id)
    ["api", "v1", "devices", id, "safe-zones"], Post ->
      safe_zones.create(request, context, id)
    ["api", "v1", "devices", _, "safe-zones"], _ ->
      web.method_not_allowed([Get, Post])

    ["api", "v1", "devices", id, "safe-zones", zone_id], Delete ->
      safe_zones.delete(context, id, zone_id)
    ["api", "v1", "devices", _, "safe-zones", _], _ ->
      web.method_not_allowed([Delete])

    ["api", "v1", "devices", id, "latest"], Get -> telemetry.latest(context, id)
    ["api", "v1", "devices", _, "latest"], _ -> web.method_not_allowed([Get])

    ["api", "v1", "devices", id, "history"], Get ->
      telemetry.history(request, context, id)
    ["api", "v1", "devices", _, "history"], _ -> web.method_not_allowed([Get])

    ["api", "v1", "devices", id, "alerts"], Get ->
      alerts.list(request, context, id)
    ["api", "v1", "devices", _, "alerts"], _ -> web.method_not_allowed([Get])

    ["api", "v1", "telemetry"], Post -> telemetry.create(request, context)
    ["api", "v1", "telemetry"], _ -> web.method_not_allowed([Post])

    _, _ -> web.not_found("Not found")
  }
}
