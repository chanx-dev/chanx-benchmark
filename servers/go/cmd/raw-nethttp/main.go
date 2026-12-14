// raw-nethttp is the baseline: coder/websocket on net/http written by hand, with
// a map of connections for the group.
package main

import (
	"context"
	"log"
	"net/http"
	"sync"

	"github.com/coder/websocket"

	"github.com/chanx-dev/chanx-benchmark/servers/go/internal/bench"
)

// outboxSize is chanx-go's default OutboxSize.
const outboxSize = 256

func echo(w http.ResponseWriter, r *http.Request) {
	c, err := websocket.Accept(w, r, nil)
	if err != nil {
		return
	}
	defer c.CloseNow()
	ctx := r.Context()
	for {
		_, data, err := c.Read(ctx)
		if err != nil {
			return
		}
		out, err := bench.Reframe("echo_response", data)
		if err != nil {
			return
		}
		if err := c.Write(ctx, websocket.MessageText, out); err != nil {
			return
		}
	}
}

type subscribers struct {
	mu   sync.RWMutex
	outs map[chan []byte]struct{}
}

func (s *subscribers) add(out chan []byte) {
	s.mu.Lock()
	s.outs[out] = struct{}{}
	s.mu.Unlock()
}

func (s *subscribers) remove(out chan []byte) {
	s.mu.Lock()
	delete(s.outs, out)
	s.mu.Unlock()
}

func (s *subscribers) send(ctx context.Context, frame []byte) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	for out := range s.outs {
		select {
		case out <- frame:
		case <-ctx.Done():
			return
		}
	}
}

func (s *subscribers) broadcast(w http.ResponseWriter, r *http.Request) {
	c, err := websocket.Accept(w, r, nil)
	if err != nil {
		return
	}
	defer c.CloseNow()
	ctx, cancel := context.WithCancel(r.Context())
	defer cancel()

	out := make(chan []byte, outboxSize)
	s.add(out)
	defer s.remove(out)
	go func() {
		defer cancel()
		for {
			select {
			case frame := <-out:
				if c.Write(ctx, websocket.MessageText, frame) != nil {
					return
				}
			case <-ctx.Done():
				return
			}
		}
	}()

	for {
		_, data, err := c.Read(ctx)
		if err != nil {
			return
		}
		frame, err := bench.Reframe("broadcast_event", data)
		if err != nil {
			return
		}
		s.send(ctx, frame)
	}
}

func main() {
	o := bench.Load()
	subs := &subscribers{outs: map[chan []byte]struct{}{}}
	mux := bench.Mux()
	mux.HandleFunc("GET /ws/echo", echo)
	mux.HandleFunc("GET /ws/broadcast", subs.broadcast)
	log.Fatal(bench.Serve(o, mux))
}
