// chanx-nethttp is chanx-go on net/http.
package main

import (
	"log"

	"go.chanx.dev/layers/redis/v201"
	"go.chanx.dev/layers/v201"
	"go.chanx.dev/layers/v201/inmemory"
	chanx "go.chanx.dev/v201"
	chanxhttp "go.chanx.dev/v201/nethttp"

	"github.com/chanx-dev/chanx-benchmark/servers/go/internal/bench"
)

type EchoMessage struct {
	chanx.BaseMessage `action:"echo"`
	Payload           bench.Payload `json:"payload"`
}

type EchoResponseMessage struct {
	chanx.BaseMessage `action:"echo_response"`
	Payload           bench.Payload `json:"payload"`
}

type BroadcastMessage struct {
	chanx.BaseMessage `action:"broadcast"`
	Payload           bench.Payload `json:"payload"`
}

type BroadcastEventMessage struct {
	chanx.BaseMessage `action:"broadcast_event"`
	Payload           bench.Payload `json:"payload"`
}

type EchoConsumer struct{}

func (EchoConsumer) HandleEcho(_ *chanx.Context, m EchoMessage) (EchoResponseMessage, error) {
	return EchoResponseMessage{Payload: m.Payload}, nil
}

type BroadcastConsumer struct{}

func (BroadcastConsumer) Groups(*chanx.Conn) []string { return []string{bench.Group} }

func (BroadcastConsumer) HandleBroadcast(ctx *chanx.Context, m BroadcastMessage) error {
	return ctx.Broadcast(BroadcastEventMessage{Payload: m.Payload})
}

func (BroadcastConsumer) Operations() map[string]chanx.Operation {
	return map[string]chanx.Operation{"HandleBroadcast": {Replies: []chanx.Message{BroadcastEventMessage{}}}}
}

func main() {
	o := bench.Load()
	var layer layers.Layer = inmemory.New()
	if o.Redis {
		pubsub, err := redis.NewPubSub(redis.PubSubOptions{Hosts: []string{o.RedisURL}})
		if err != nil {
			log.Fatal(err)
		}
		layer = pubsub
	}
	engine := chanx.New(chanx.Config{Layers: layers.Set{"default": layer}})
	engine.Handle("/ws/echo", EchoConsumer{})
	engine.Handle("/ws/broadcast", BroadcastConsumer{})

	mux := bench.Mux()
	chanxhttp.Mount(mux, engine)
	log.Fatal(bench.Serve(o, mux))
}
