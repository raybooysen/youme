package handler

import (
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/raymonddeng/youme-proxy/internal/eazable"
)

func testLogger() *slog.Logger {
	return slog.New(slog.NewTextHandler(io.Discard, nil))
}

func TestStatusHandler(t *testing.T) {
	// Mock Eazable server
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/api/users/open/maintenance" {
			t.Errorf("unexpected path: %s", r.URL.Path)
		}
		json.NewEncoder(w).Encode(eazable.APIResponse{
			Code: 0,
			Data: nil,
			Flag: true,
			Msg:  "Success",
		})
	}))
	defer srv.Close()

	// Create client pointing to mock server
	client := eazable.NewClient(eazable.Config{BaseURL: srv.URL}, testLogger())

	// Create request
	req := httptest.NewRequest("GET", "/api/v1/status", nil)
	w := httptest.NewRecorder()

	// Call handler
	StatusHandler(client, testLogger()).ServeHTTP(w, req)

	// Assertions
	if w.Code != http.StatusOK {
		t.Errorf("expected 200, got %d", w.Code)
	}
	if w.Header().Get("Content-Type") != "application/json" {
		t.Errorf("expected application/json, got %s", w.Header().Get("Content-Type"))
	}

	var resp eazable.APIResponse
	if err := json.Unmarshal(w.Body.Bytes(), &resp); err != nil {
		t.Fatalf("failed to parse response: %v", err)
	}
	if resp.Code != 0 {
		t.Errorf("expected code 0, got %d", resp.Code)
	}
	if !resp.Flag {
		t.Errorf("expected flag true, got false")
	}
}

func TestStatusHandler_UpstreamError(t *testing.T) {
	// Mock Eazable server returning 500
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
	}))
	defer srv.Close()

	client := eazable.NewClient(eazable.Config{BaseURL: srv.URL}, testLogger())

	req := httptest.NewRequest("GET", "/api/v1/status", nil)
	w := httptest.NewRecorder()

	StatusHandler(client, testLogger()).ServeHTTP(w, req)

	if w.Code != http.StatusBadGateway {
		t.Errorf("expected 502, got %d", w.Code)
	}
}
