package main

import (
	"context"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"syscall"
	"time"

	"github.com/raymonddeng/youme-proxy/internal/eazable"
	"github.com/raymonddeng/youme-proxy/internal/handler"
)

func main() {
	// Configure logging.
	logLevel := slog.LevelInfo
	switch strings.ToLower(os.Getenv("LOG_LEVEL")) {
	case "debug":
		logLevel = slog.LevelDebug
	case "warn":
		logLevel = slog.LevelWarn
	case "error":
		logLevel = slog.LevelError
	}
	logger := slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{Level: logLevel}))

	// Read config from env.
	phone := os.Getenv("EAZABLE_PHONE")
	password := os.Getenv("EAZABLE_PASSWORD")
	country := os.Getenv("EAZABLE_COUNTRY")
	apiKey := os.Getenv("API_KEY")
	port := os.Getenv("PORT")

	if phone == "" || password == "" {
		logger.Error("EAZABLE_PHONE and EAZABLE_PASSWORD are required")
		os.Exit(1)
	}
	if apiKey == "" {
		logger.Error("API_KEY is required")
		os.Exit(1)
	}
	if port == "" {
		port = "7777"
	}

	// Create Eazable client.
	client := eazable.NewClient(eazable.Config{
		Phone:    phone,
		Password: password,
		CountryCode: country,
	}, logger)

	// Query doors at startup to surface available doors and warm the name cache.
	logger.Info("querying doors")
	if doors, err := client.GetDoors(); err != nil {
		logger.Warn("failed to query doors at startup", "error", err)
	} else {
		logger.Info("doors retrieved", "count", len(doors))
		for _, d := range doors {
			logger.Info("door", "door_id", d.DoorID, "door_name", d.DisplayName)
		}
	}

	// Set up routes.
	mux := http.NewServeMux()

	// Public endpoints.
	mux.Handle("GET /healthz", handler.HealthHandler())

	// Protected endpoints.
	authMW := handler.APIKeyAuth(apiKey)
	mux.Handle("GET /api/v1/doors", authMW(handler.DoorsHandler(client, logger)))
	mux.Handle("GET /api/v1/status", authMW(handler.StatusHandler(client, logger)))
	mux.Handle("POST /api/v1/doors/", authMW(handler.UnlockHandler(client, logger)))

	server := &http.Server{
		Addr:         ":" + port,
		Handler:      mux,
		ReadTimeout:  10 * time.Second,
		WriteTimeout: 30 * time.Second,
		IdleTimeout:  60 * time.Second,
	}

	// Graceful shutdown.
	go func() {
		sigCh := make(chan os.Signal, 1)
		signal.Notify(sigCh, syscall.SIGINT, syscall.SIGTERM)
		sig := <-sigCh
		logger.Info("shutting down", "signal", sig.String())
		ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		server.Shutdown(ctx)
	}()

	logger.Info("starting youme-proxy", "port", port)
	if err := server.ListenAndServe(); err != http.ErrServerClosed {
		logger.Error("server error", "error", err)
		os.Exit(1)
	}
	logger.Info("server stopped")
}
