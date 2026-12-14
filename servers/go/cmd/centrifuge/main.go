// centrifuge serves both scenarios on Centrifuge: echo is an RPC, a broadcast is
// a publication to a channel the clients subscribe to.
package main

import (
	"context"
	"encoding/json"
	"log"
	"net/http"

	"github.com/centrifugal/centrifuge"

	"github.com/chanx-dev/chanx-benchmark/servers/go/internal/bench"
)

func echo(data []byte) ([]byte, error) {
	var payload bench.Payload
	if err := json.Unmarshal(data, &payload); err != nil {
		return nil, err
	}
	return json.Marshal(payload)
}

func main() {
	o := bench.Load()
	node, err := centrifuge.New(centrifuge.Config{})
	if err != nil {
		log.Fatal(err)
	}
	if o.Redis {
		shard, err := centrifuge.NewRedisShard(node, centrifuge.RedisShardConfig{Address: o.RedisAddr()})
		if err != nil {
			log.Fatal(err)
		}
		broker, err := centrifuge.NewRedisBroker(node, centrifuge.RedisBrokerConfig{Shards: []*centrifuge.RedisShard{shard}})
		if err != nil {
			log.Fatal(err)
		}
		node.SetBroker(broker)
	}

	node.OnConnecting(func(context.Context, centrifuge.ConnectEvent) (centrifuge.ConnectReply, error) {
		return centrifuge.ConnectReply{Credentials: &centrifuge.Credentials{}}, nil
	})
	node.OnConnect(func(client *centrifuge.Client) {
		client.OnRPC(func(e centrifuge.RPCEvent, reply centrifuge.RPCCallback) {
			out, err := echo(e.Data)
			reply(centrifuge.RPCReply{Data: out}, err)
		})
		client.OnSubscribe(func(_ centrifuge.SubscribeEvent, reply centrifuge.SubscribeCallback) {
			reply(centrifuge.SubscribeReply{}, nil)
		})
		client.OnPublish(func(_ centrifuge.PublishEvent, reply centrifuge.PublishCallback) {
			reply(centrifuge.PublishReply{}, nil)
		})
	})
	if err := node.Run(); err != nil {
		log.Fatal(err)
	}

	mux := bench.Mux()
	mux.Handle("GET /connection/websocket", centrifuge.NewWebsocketHandler(node, centrifuge.WebsocketConfig{
		CheckOrigin: func(*http.Request) bool { return true },
	}))
	log.Fatal(bench.Serve(o, mux))
}
