package handler

import (
	"encoding/json"
	"fmt"
	"log/slog"
	"net/http"
	"strconv"
	"strings"

	"github.com/raymonddeng/youme-proxy/internal/eazable"
)

// DoorsHandler handles GET /api/v1/doors — lists available doors.
func DoorsHandler(client *eazable.Client, logger *slog.Logger) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		doors, err := client.GetDoors()
		if err != nil {
			logger.Error("failed to get doors", "error", err)
			http.Error(w, fmt.Sprintf(`{"error":"%s"}`, err.Error()), http.StatusBadGateway)
			return
		}

		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(doors)
	}
}

// UnlockHandler handles POST /api/v1/doors/{doorId}/unlock.
func UnlockHandler(client *eazable.Client, logger *slog.Logger) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		// Extract door ID from path: /api/v1/doors/{doorId}/unlock
		parts := strings.Split(strings.Trim(r.URL.Path, "/"), "/")
		// Expected: api / v1 / doors / {doorId} / unlock
		if len(parts) != 5 {
			http.Error(w, `{"error":"invalid path"}`, http.StatusBadRequest)
			return
		}
		doorIDStr := parts[3]
		doorID, err := strconv.Atoi(doorIDStr)
		if err != nil {
			http.Error(w, `{"error":"invalid door ID"}`, http.StatusBadRequest)
			return
		}

		doorName := client.DoorName(doorID)

		logger.Info("unlocking door", "door_id", doorID, "door_name", doorName)

		err = client.UnlockDoor(doorID)
		if err != nil {
			logger.Error("failed to unlock door", "door_id", doorID, "door_name", doorName, "error", err)
			http.Error(w, fmt.Sprintf(`{"error":"%s"}`, err.Error()), http.StatusBadGateway)
			return
		}

		logger.Info("door unlocked", "door_id", doorID, "door_name", doorName)

		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(map[string]bool{"success": true})
	}
}
