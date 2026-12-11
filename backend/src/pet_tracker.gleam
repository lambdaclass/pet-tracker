//// Application entrypoint: loads configuration and starts the supervision
//// tree with the PostgreSQL pool and the HTTP server.

import gleam/erlang/process
import gleam/io
import gleam/option.{None, Some}
import gleam/otp/static_supervisor as supervisor
import mist
import pet_tracker/config
import pet_tracker/db
import pet_tracker/router
import pet_tracker/web
import pog
import wisp
import wisp/wisp_mist

pub fn main() -> Nil {
  wisp.configure_logger()

  let config = case config.load() {
    Ok(config) -> config
    Error(message) -> {
      io.println_error("Invalid configuration: " <> message)
      halt(1)
    }
  }

  let secret_key_base = case config.secret_key_base {
    Some(key) -> key
    None -> {
      wisp.log_warning("SECRET_KEY_BASE is not set; using a random key")
      wisp.random_string(64)
    }
  }

  // The pool registers under this name; handlers reach it through the
  // `pog.Connection` stored in the request context.
  let pool_name = process.new_name("pet_tracker_db")
  let context = web.Context(db: pog.named_connection(pool_name))

  let http_server =
    router.handle_request(_, context)
    |> wisp_mist.handler(secret_key_base)
    |> mist.new
    |> mist.bind("0.0.0.0")
    |> mist.port(config.port)
    |> mist.supervised

  let assert Ok(_) =
    supervisor.new(supervisor.OneForOne)
    |> supervisor.add(db.pool(config, pool_name))
    |> supervisor.add(http_server)
    |> supervisor.start
    as "failed to start the application supervision tree"

  process.sleep_forever()
}

@external(erlang, "erlang", "halt")
fn halt(status: Int) -> a
