package eazable

import (
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
)

func testLogger() *slog.Logger {
	return slog.New(slog.NewTextHandler(io.Discard, nil))
}

func TestLogin_Success(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/api/users/auth/singeIn" {
			t.Errorf("unexpected path: %s", r.URL.Path)
		}
		if r.Method != "POST" {
			t.Errorf("unexpected method: %s", r.Method)
		}
		if r.Header.Get("content-type") != "application/x-www-form-urlencoded" {
			t.Errorf("unexpected content-type: %s", r.Header.Get("content-type"))
		}

		r.ParseForm()
		if r.FormValue("account") != "91234567" {
			t.Errorf("unexpected account: %s", r.FormValue("account"))
		}
		if r.FormValue("country") != "65" {
			t.Errorf("unexpected country: %s", r.FormValue("country"))
		}

		json.NewEncoder(w).Encode(APIResponse{
			Code: 0,
			Data: json.RawMessage(`{"id":12345,"token":"abc123","phone":"91234567","userName":"testuser","role":1}`),
			Flag: true,
			Msg:  "Success",
		})
	}))
	defer srv.Close()

	client := NewClient(Config{
		BaseURL:     srv.URL,
		Phone:       "91234567",
		Password: "fakepass",
		CountryCode: "65",
	}, testLogger())

	err := client.Login()
	if err != nil {
		t.Fatalf("Login() error: %v", err)
	}
	if client.token != "abc123" {
		t.Errorf("expected token abc123, got %s", client.token)
	}
	if client.userID != 12345 {
		t.Errorf("expected userID 12345, got %d", client.userID)
	}
}

func TestLogin_Failure(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		json.NewEncoder(w).Encode(APIResponse{
			Code: -9999,
			Msg:  "Invalid credentials",
		})
	}))
	defer srv.Close()

	client := NewClient(Config{
		BaseURL:     srv.URL,
		Phone:       "bad",
		Password: "bad",
	}, testLogger())

	err := client.Login()
	if err == nil {
		t.Fatal("expected error, got nil")
	}
}

func TestGetDoors_Success(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/v1/api/users/auth/singeIn":
			json.NewEncoder(w).Encode(APIResponse{
				Code: 0,
				Data: json.RawMessage(`{"id":1,"token":"tok","phone":"x","userName":"x","role":1}`),
				Flag: true,
				Msg:  "Success",
			})
		case "/v1/api/users/property/doors":
			// Verify auth headers are set.
			if r.Header.Get("token") != "tok" {
				t.Errorf("expected token header 'tok', got '%s'", r.Header.Get("token"))
			}
			json.NewEncoder(w).Encode(APIResponse{
				Code: 0,
				Data: json.RawMessage(`[{"doorId":30052,"id":30052,"displayName":"Side Gate","doorType":2,"showLock":true,"showQr":true,"sipAccount":"sip1"}]`),
				Flag: true,
				Msg:  "Success",
			})
		default:
			t.Errorf("unexpected path: %s", r.URL.Path)
		}
	}))
	defer srv.Close()

	client := NewClient(Config{BaseURL: srv.URL, Phone: "x", Password: "x"}, testLogger())

	doors, err := client.GetDoors()
	if err != nil {
		t.Fatalf("GetDoors() error: %v", err)
	}
	if len(doors) != 1 {
		t.Fatalf("expected 1 door, got %d", len(doors))
	}
	if doors[0].DoorID != 30052 {
		t.Errorf("expected doorId 30052, got %d", doors[0].DoorID)
	}
	if doors[0].DisplayName != "Side Gate" {
		t.Errorf("expected Side Gate, got %s", doors[0].DisplayName)
	}
}

func TestDoorName_CachedAfterGetDoors(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/v1/api/users/auth/singeIn":
			json.NewEncoder(w).Encode(APIResponse{
				Code: 0,
				Data: json.RawMessage(`{"id":1,"token":"tok","phone":"x","userName":"x","role":1}`),
				Flag: true,
				Msg:  "Success",
			})
		case "/v1/api/users/property/doors":
			json.NewEncoder(w).Encode(APIResponse{
				Code: 0,
				Data: json.RawMessage(`[{"doorId":30052,"id":30052,"displayName":"Side Gate","doorType":2,"showLock":true,"showQr":true,"sipAccount":"sip1"}]`),
				Flag: true,
				Msg:  "Success",
			})
		default:
			t.Errorf("unexpected path: %s", r.URL.Path)
		}
	}))
	defer srv.Close()

	client := NewClient(Config{BaseURL: srv.URL, Phone: "x", Password: "x"}, testLogger())

	// Before any fetch, the cache is empty.
	if name := client.DoorName(30052); name != "" {
		t.Errorf("expected empty name before fetch, got %q", name)
	}

	if _, err := client.GetDoors(); err != nil {
		t.Fatalf("GetDoors() error: %v", err)
	}

	// After fetch, the door name is cached.
	if name := client.DoorName(30052); name != "Side Gate" {
		t.Errorf("expected 'Side Gate', got %q", name)
	}
	// Unknown door IDs return empty.
	if name := client.DoorName(99999); name != "" {
		t.Errorf("expected empty name for unknown door, got %q", name)
	}
}

func TestUnlockDoor_AutoRelogin(t *testing.T) {
	var loginCount atomic.Int32

	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/v1/api/users/auth/singeIn":
			loginCount.Add(1)
			json.NewEncoder(w).Encode(APIResponse{
				Code: 0,
				Data: json.RawMessage(`{"id":1,"token":"tok","phone":"x","userName":"x","role":1}`),
				Flag: true,
				Msg:  "Success",
			})
		case "/v1/api/users/property/doors/30052/openRecord":
			if loginCount.Load() < 2 {
				// First attempt: token expired.
				json.NewEncoder(w).Encode(APIResponse{Code: -200, Msg: "Please login again"})
			} else {
				// After re-login: success.
				json.NewEncoder(w).Encode(APIResponse{Code: 0, Flag: true, Msg: "Success"})
			}
		default:
			t.Errorf("unexpected path: %s", r.URL.Path)
		}
	}))
	defer srv.Close()

	client := NewClient(Config{BaseURL: srv.URL, Phone: "x", Password: "x"}, testLogger())

	err := client.UnlockDoor(30052)
	if err != nil {
		t.Fatalf("UnlockDoor() error: %v", err)
	}
	if loginCount.Load() != 2 {
		t.Errorf("expected 2 logins (initial + re-login), got %d", loginCount.Load())
	}
}

func TestUnlockDoor_Success(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/v1/api/users/auth/singeIn":
			json.NewEncoder(w).Encode(APIResponse{
				Code: 0,
				Data: json.RawMessage(`{"id":1,"token":"tok","phone":"x","userName":"x","role":1}`),
				Flag: true,
				Msg:  "Success",
			})
		case "/v1/api/users/property/doors/30053/openRecord":
			if r.Method != "POST" {
				t.Errorf("expected POST, got %s", r.Method)
			}
			json.NewEncoder(w).Encode(APIResponse{Code: 0, Flag: true, Msg: "Success"})
		default:
			t.Errorf("unexpected path: %s", r.URL.Path)
		}
	}))
	defer srv.Close()

	client := NewClient(Config{BaseURL: srv.URL, Phone: "x", Password: "x"}, testLogger())

	err := client.UnlockDoor(30053)
	if err != nil {
		t.Fatalf("UnlockDoor() error: %v", err)
	}
}

func TestGetMaintenanceStatus(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/api/users/open/maintenance" {
			t.Errorf("unexpected path: %s", r.URL.Path)
		}
		json.NewEncoder(w).Encode(APIResponse{
			Code: 0,
			Data: nil,
			Flag: true,
			Msg:  "Success",
		})
	}))
	defer srv.Close()

	client := NewClient(Config{BaseURL: srv.URL}, testLogger())

	status, err := client.GetMaintenanceStatus()
	if err != nil {
		t.Fatalf("GetMaintenanceStatus() error: %v", err)
	}
	if status.Code != 0 {
		t.Errorf("expected Code 0, got %d", status.Code)
	}
	if !status.Flag {
		t.Errorf("expected Flag true, got false")
	}
}
