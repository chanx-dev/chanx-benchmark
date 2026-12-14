// melody serves both scenarios on melody: sessions and broadcast, with messages
// parsed by hand.
package main

import (
	"log"
	"net/http"

	"github.com/olahol/melody"

	"github.com/chanx-dev/chanx-benchmark/servers/go/internal/bench"
)

func server() *melody.Melody {
	m := melody.New()
	// The default of 512 bytes is below the larger benchmark payloads.
	m.Config.MaxMessageSize = 1 << 20
	return m
}

func main() {
	o := bench.Load()

	echo := server()
	echo.HandleMessage(func(s *melody.Session, data []byte) {
		if out, err := bench.Reframe("echo_response", data); err == nil {
			_ = s.Write(out)
		}
	})

	broadcast := server()
	broadcast.HandleMessage(func(_ *melody.Session, data []byte) {
		if out, err := bench.Reframe("broadcast_event", data); err == nil {
			_ = broadcast.Broadcast(out)
		}
	})

	mux := bench.Mux()
	mux.HandleFunc("GET /ws/echo", func(w http.ResponseWriter, r *http.Request) { _ = echo.HandleRequest(w, r) })
	mux.HandleFunc("GET /ws/broadcast", func(w http.ResponseWriter, r *http.Request) { _ = broadcast.HandleRequest(w, r) })
	log.Fatal(bench.Serve(o, mux))
}
