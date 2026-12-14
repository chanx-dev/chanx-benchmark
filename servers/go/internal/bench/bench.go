// Package bench holds what the Go servers share: the settings read from the
// environment, the payload, and the listener.
package bench

import (
	"encoding/json"
	"net/http"
	"os"
	"runtime"
	"strconv"
	"strings"
)

const Group = "bench"

type Payload struct {
	Data string  `json:"data"`
	TS   float64 `json:"ts"`
}

type frame struct {
	Action  string  `json:"action"`
	Payload Payload `json:"payload"`
}

// Reframe parses a frame and returns it under another action.
func Reframe(action string, data []byte) ([]byte, error) {
	var in frame
	if err := json.Unmarshal(data, &in); err != nil {
		return nil, err
	}
	return json.Marshal(frame{Action: action, Payload: in.Payload})
}

type Options struct {
	Port     string
	Redis    bool
	RedisURL string
}

// RedisAddr is the host:port of RedisURL.
func (o Options) RedisAddr() string {
	return strings.TrimPrefix(o.RedisURL, "redis://")
}

// Load reads the settings and applies BENCH_THREADS to GOMAXPROCS.
func Load() Options {
	if n, _ := strconv.Atoi(os.Getenv("BENCH_THREADS")); n > 0 {
		runtime.GOMAXPROCS(n)
	}
	o := Options{Port: os.Getenv("BENCH_PORT"), RedisURL: os.Getenv("REDIS_URL")}
	if o.Port == "" {
		o.Port = "8000"
	}
	if o.RedisURL == "" {
		o.RedisURL = "redis://127.0.0.1:6399"
	}
	o.Redis = os.Getenv("BENCH_LAYER") == "redis"
	return o
}

func Mux() *http.ServeMux {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"status":"ok"}`))
	})
	return mux
}

func Serve(o Options, h http.Handler) error {
	return http.ListenAndServe("127.0.0.1:"+o.Port, h)
}
