package api

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"

	"opentgtylab/braind/internal/cases"
	"opentgtylab/braind/internal/runtime"
)

const APIVersion = "v1"

type Server struct {
	RepoRoot   string
	Repository *cases.Repository
	Supervisor *runtime.Supervisor
	AccessToken string
	CORSOrigins []string
	mux         *http.ServeMux
}

func NewServer(repoRoot string) (*Server, error) {
	repo, err := cases.NewRepository(repoRoot)
	if err != nil {
		return nil, err
	}
	origins := strings.Split(envOr("BRAIN_CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173"), ",")
	for i := range origins {
		origins[i] = strings.TrimSpace(origins[i])
	}
	s := &Server{
		RepoRoot:    repo.RepoRoot,
		Repository:  repo,
		Supervisor:  runtime.NewSupervisor(repo),
		AccessToken: os.Getenv("BRAIN_ACCESS_TOKEN"),
		CORSOrigins: origins,
		mux:         http.NewServeMux(),
	}
	s.routes()
	return s, nil
}

func (s *Server) Handler() http.Handler {
	return s.withCORS(s.mux)
}

func (s *Server) routes() {
	s.mux.HandleFunc("GET /api/v1/health", s.handleHealth)
	s.mux.HandleFunc("GET /api/v1/capabilities", s.auth(s.handleCapabilities))
	s.mux.HandleFunc("GET /api/v1/cases", s.auth(s.handleListCases))
	s.mux.HandleFunc("POST /api/v1/cases", s.auth(s.handleCreateCase))
	s.mux.HandleFunc("GET /api/v1/cases/{id}", s.auth(s.handleGetCase))
	s.mux.HandleFunc("GET /api/v1/cases/{id}/timeline", s.auth(s.handleTimeline))
	s.mux.HandleFunc("GET /api/v1/cases/{id}/events", s.auth(s.handleEventsSSE))
	s.mux.HandleFunc("POST /api/v1/cases/{id}/commands/start", s.auth(s.handleStart))
	s.mux.HandleFunc("POST /api/v1/cases/{id}/commands/cancel", s.auth(s.handleCancel))
	s.mux.HandleFunc("GET /api/v1/cases/{id}/runs", s.auth(s.handleRuns))
	s.mux.HandleFunc("GET /api/v1/cases/{id}/knowledge-graph", s.auth(s.handleKnowledgeGraph))
	s.mux.HandleFunc("GET /api/v1/cases/{id}/operational-graph", s.auth(s.handleOperationalGraph))
}

func envOr(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func (s *Server) withCORS(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		origin := r.Header.Get("Origin")
		allowed := false
		for _, o := range s.CORSOrigins {
			if o == origin || o == "*" {
				allowed = true
				break
			}
		}
		if allowed && origin != "" {
			w.Header().Set("Access-Control-Allow-Origin", origin)
		} else if origin == "" {
			// non-browser
		} else if len(s.CORSOrigins) > 0 {
			// still set first for simple local tools when origin mismatches? Prefer strict.
		}
		w.Header().Set("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
		w.Header().Set("Access-Control-Allow-Headers", "Authorization, Content-Type, Last-Event-ID")
		if r.Method == http.MethodOptions {
			w.WriteHeader(http.StatusNoContent)
			return
		}
		next.ServeHTTP(w, r)
	})
}

type handlerFunc func(http.ResponseWriter, *http.Request)

func (s *Server) auth(next handlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		if s.AccessToken != "" {
			auth := r.Header.Get("Authorization")
			if auth != "Bearer "+s.AccessToken {
				writeError(w, http.StatusUnauthorized, "invalid dashboard token")
				return
			}
		}
		next(w, r)
	}
}

func (s *Server) handleHealth(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]any{
		"status":      "ok",
		"repo_root":   s.RepoRoot,
		"api_version": APIVersion,
	})
}

func (s *Server) handleCapabilities(w http.ResponseWriter, r *http.Request) {
	caps := s.Supervisor.Capabilities()
	items := make([]map[string]any, 0, len(caps))
	for _, c := range caps {
		items = append(items, map[string]any{
			"id": c.ID, "label": c.Label, "status": c.Status, "detail": c.Detail, "provenance": string(c.Provenance),
		})
	}
	writeJSON(w, http.StatusOK, map[string]any{"capabilities": items})
}

func (s *Server) handleListCases(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]any{"cases": s.Repository.ListCases()})
}

type createCaseBody struct {
	TargetURL  string         `json:"target_url"`
	Name       *string        `json:"name"`
	Scope      []string       `json:"scope"`
	PolicyMode string         `json:"policy_mode"`
	Lane       string         `json:"lane"`
	Objective  map[string]any `json:"objective"`
}

func (s *Server) handleCreateCase(w http.ResponseWriter, r *http.Request) {
	var body createCaseBody
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
		writeError(w, http.StatusUnprocessableEntity, err.Error())
		return
	}
	if body.PolicyMode == "" {
		body.PolicyMode = "guided"
	}
	if body.Lane == "" {
		body.Lane = "web"
	}
	snap, err := s.Repository.Create(cases.CreateInput{
		TargetURL:  body.TargetURL,
		Name:       body.Name,
		Scope:      body.Scope,
		PolicyMode: body.PolicyMode,
		Lane:       body.Lane,
		Objective:  body.Objective,
	})
	if err != nil {
		writeError(w, http.StatusUnprocessableEntity, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, snap)
}

func (s *Server) caseOr404(w http.ResponseWriter, id string) (map[string]any, bool) {
	snap, err := s.Repository.Snapshot(id)
	if err != nil {
		writeError(w, http.StatusNotFound, err.Error())
		return nil, false
	}
	return snap, true
}

func (s *Server) handleGetCase(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	snap, ok := s.caseOr404(w, id)
	if !ok {
		return
	}
	writeJSON(w, http.StatusOK, snap)
}

func (s *Server) handleTimeline(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	if _, ok := s.caseOr404(w, id); !ok {
		return
	}
	after := 0
	if v := r.URL.Query().Get("after_revision"); v != "" {
		if n, err := strconv.Atoi(v); err == nil {
			after = n
		}
	}
	events, err := s.Repository.EventsAfter(id, after)
	if err != nil {
		writeError(w, http.StatusNotFound, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"events": events})
}

func (s *Server) handleKnowledgeGraph(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	if _, ok := s.caseOr404(w, id); !ok {
		return
	}
	graph, err := s.Repository.KnowledgeGraph(id)
	if err != nil {
		writeError(w, http.StatusInternalServerError, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, graph)
}

func (s *Server) handleOperationalGraph(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	if _, ok := s.caseOr404(w, id); !ok {
		return
	}
	writeJSON(w, http.StatusOK, s.Supervisor.OperationalGraph(id))
}

func (s *Server) handleRuns(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	if _, ok := s.caseOr404(w, id); !ok {
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"runs": s.Supervisor.ListRuns(id)})
}

type commandBody struct {
	ExpectedRevision *int   `json:"expected_revision"`
	IdempotencyKey   string `json:"idempotency_key"`
	Adapter          string `json:"adapter"`
}

func (s *Server) handleStart(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	snap, ok := s.caseOr404(w, id)
	if !ok {
		return
	}
	var body commandBody
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
		writeError(w, http.StatusUnprocessableEntity, err.Error())
		return
	}
	if len(body.IdempotencyKey) < 8 || len(body.IdempotencyKey) > 128 {
		writeError(w, http.StatusUnprocessableEntity, "idempotency_key length must be 8..128")
		return
	}
	if body.Adapter == "" {
		body.Adapter = "synthetic"
	}
	if existing := s.Supervisor.FindByIdempotency(id, body.IdempotencyKey); existing != nil {
		writeJSON(w, http.StatusOK, map[string]any{"run": existing.ToMap(), "idempotent": true})
		return
	}
	if body.ExpectedRevision != nil {
		rev, _ := snap["revision"].(int)
		// revision may decode as float from prior maps; Snapshot uses int.
		if revF, ok := snap["revision"].(float64); ok {
			rev = int(revF)
		}
		if rev != *body.ExpectedRevision {
			writeError(w, http.StatusConflict, "revision conflict")
			return
		}
		_, err := s.Repository.Append(id, "brain.command.accepted", map[string]any{
			"command": "start", "idempotency_key": body.IdempotencyKey, "adapter": body.Adapter,
		}, "brain-api", body.ExpectedRevision)
		if err != nil {
			if strings.Contains(err.Error(), "revision conflict") {
				writeError(w, http.StatusConflict, "revision conflict")
				return
			}
			writeError(w, http.StatusInternalServerError, err.Error())
			return
		}
	} else {
		_, _ = s.Repository.Append(id, "brain.command.accepted", map[string]any{
			"command": "start", "idempotency_key": body.IdempotencyKey, "adapter": body.Adapter,
		}, "brain-api", nil)
	}
	run, err := s.Supervisor.Start(r.Context(), id, body.Adapter, body.IdempotencyKey)
	if err != nil {
		writeError(w, http.StatusInternalServerError, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"run": run.ToMap(), "idempotent": false})
}

func (s *Server) handleCancel(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	if _, ok := s.caseOr404(w, id); !ok {
		return
	}
	var body commandBody
	_ = json.NewDecoder(r.Body).Decode(&body)
	run, err := s.Supervisor.Cancel(id)
	if err != nil {
		writeError(w, http.StatusInternalServerError, err.Error())
		return
	}
	if run == nil {
		writeError(w, http.StatusConflict, "no active run")
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"run": run.ToMap()})
}

func (s *Server) handleEventsSSE(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	if _, ok := s.caseOr404(w, id); !ok {
		return
	}
	cursor := 0
	if last := r.Header.Get("Last-Event-ID"); last != "" {
		if n, err := strconv.Atoi(last); err == nil {
			cursor = n
		}
	}
	flusher, ok := w.(http.Flusher)
	if !ok {
		writeError(w, http.StatusInternalServerError, "streaming unsupported")
		return
	}
	w.Header().Set("Content-Type", "text/event-stream")
	w.Header().Set("Cache-Control", "no-cache")
	w.Header().Set("Connection", "keep-alive")
	w.Header().Set("X-Accel-Buffering", "no")
	fmt.Fprintf(w, "event: brain.connected\ndata: {\"status\":\"connected\"}\n\n")
	flusher.Flush()

	ctx := r.Context()
	ticker := time.NewTicker(1 * time.Second)
	defer ticker.Stop()
	for {
		events, err := s.Repository.EventsAfter(id, cursor)
		if err == nil {
			for _, event := range events {
				rev := 0
				switch v := event["revision"].(type) {
				case int:
					rev = v
				case float64:
					rev = int(v)
				case json.Number:
					i, _ := v.Int64()
					rev = int(i)
				}
				cursor = rev
				payload, _ := json.Marshal(event)
				fmt.Fprintf(w, "id: %d\ndata: %s\n\n", cursor, payload)
				flusher.Flush()
			}
		}
		fmt.Fprintf(w, ": heartbeat\n\n")
		flusher.Flush()
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
		}
	}
}

func writeJSON(w http.ResponseWriter, status int, value any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	enc := json.NewEncoder(w)
	enc.SetEscapeHTML(false)
	_ = enc.Encode(value)
}

func writeError(w http.ResponseWriter, status int, detail string) {
	writeJSON(w, status, map[string]any{"detail": detail})
}

// ListenAndServe starts the HTTP server.
func (s *Server) ListenAndServe(ctx context.Context, addr string) error {
	srv := &http.Server{Addr: addr, Handler: s.Handler()}
	go func() {
		<-ctx.Done()
		shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		_ = srv.Shutdown(shutdownCtx)
	}()
	err := srv.ListenAndServe()
	if err == http.ErrServerClosed {
		return nil
	}
	return err
}
