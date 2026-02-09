package handler

import (
	"encoding/json"
	"fmt"
	"log/slog"
	"net/http"

	"github.com/raymonddeng/youme-proxy/internal/eazable"
)

// StatusHandler handles GET /api/v1/status — checks system maintenance status.
func StatusHandler(client *eazable.Client, logger *slog.Logger) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		resp, err := client.GetMaintenanceStatus()
		if err != nil {
			logger.Error("failed to get maintenance status", "error", err)
			http.Error(w, fmt.Sprintf(`{"error":"%s"}`, err.Error()), http.StatusBadGateway)
			return
		}

		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(resp)
	}
}
