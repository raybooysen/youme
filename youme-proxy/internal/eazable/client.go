package eazable

import (
	"crypto/md5"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"net/url"
	"strings"
	"sync"
	"time"
)

const (
	defaultBaseURL   = "https://gw.eazable.asia"
	appVersion       = "3.1.22"
	patchVersion     = "2"
	deviceNo         = "youme-proxy"
	codeSuccess      = 0
	codeTokenExpired = -200
)

// APIResponse is the envelope returned by all Eazable endpoints.
type APIResponse struct {
	Code int             `json:"code"`
	Data json.RawMessage `json:"data"`
	Flag bool            `json:"flag"`
	Msg  string          `json:"msg"`
}

// LoginData is the data field from a successful login.
type LoginData struct {
	ID       int    `json:"id"`
	Token    string `json:"token"`
	Phone    string `json:"phone"`
	UserName string `json:"userName"`
	Role     int    `json:"role"`
}

// Door represents a door from the doors endpoint.
type Door struct {
	DoorID      int    `json:"doorId"`
	ID          int    `json:"id"`
	DisplayName string `json:"displayName"`
	DoorType    int    `json:"doorType"`
	ShowLock    bool   `json:"showLock"`
	ShowQR      bool   `json:"showQr"`
	SIPAccount  string `json:"sipAccount"`
}

// Config holds credentials and settings for the Eazable client.
type Config struct {
	BaseURL     string
	Phone       string
	Password    string
	CountryCode string
}

// md5Hash returns the hex-encoded MD5 hash of s.
func md5Hash(s string) string {
	h := md5.Sum([]byte(s))
	return hex.EncodeToString(h[:])
}

// Client manages authentication and API calls to the Eazable backend.
type Client struct {
	cfg    Config
	http   *http.Client
	mu     sync.RWMutex
	token  string
	userID int
	doors  map[int]string // door ID -> display name, populated by GetDoors
	logger *slog.Logger
}

// NewClient creates a new Eazable API client.
func NewClient(cfg Config, logger *slog.Logger) *Client {
	if cfg.BaseURL == "" {
		cfg.BaseURL = defaultBaseURL
	}
	if cfg.CountryCode == "" {
		cfg.CountryCode = "65"
	}
	return &Client{
		cfg:    cfg,
		http:   &http.Client{Timeout: 15 * time.Second},
		logger: logger,
	}
}

func (c *Client) userAgent() string {
	return fmt.Sprintf("EP%s(youme-proxy: server Linux 6)(%d)", appVersion, c.userID)
}

func (c *Client) setAuthHeaders(req *http.Request) {
	c.mu.RLock()
	defer c.mu.RUnlock()
	req.Header.Set("deviceno", deviceNo)
	req.Header.Set("token", c.token)
	req.Header.Set("refresh-token", c.token)
	req.Header.Set("userid", fmt.Sprintf("%d", c.userID))
	req.Header.Set("patchversion", patchVersion)
	req.Header.Set("user-agent", c.userAgent())
	req.Header.Set("content-type", "application/x-www-form-urlencoded")
}

func (c *Client) doRequest(req *http.Request) (*APIResponse, error) {
	resp, err := c.http.Do(req)
	if err != nil {
		return nil, fmt.Errorf("http request failed: %w", err)
	}
	defer resp.Body.Close()

	body, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, fmt.Errorf("reading response body: %w", err)
	}

	var apiResp APIResponse
	if err := json.Unmarshal(body, &apiResp); err != nil {
		return nil, fmt.Errorf("parsing response JSON: %w (body: %s)", err, string(body))
	}
	return &apiResp, nil
}

// Login authenticates with the Eazable API and caches the token.
func (c *Client) Login() error {
	form := url.Values{}
	form.Set("country", c.cfg.CountryCode)
	form.Set("account", c.cfg.Phone)
	form.Set("password", md5Hash(c.cfg.Password))

	reqURL := c.cfg.BaseURL + "/v1/api/users/auth/singeIn"
	req, err := http.NewRequest("POST", reqURL, strings.NewReader(form.Encode()))
	if err != nil {
		return fmt.Errorf("creating login request: %w", err)
	}

	// Pre-login headers (no token yet).
	req.Header.Set("deviceno", deviceNo)
	req.Header.Set("token", "")
	req.Header.Set("refresh-token", "")
	req.Header.Set("userid", "0")
	req.Header.Set("patchversion", patchVersion)
	req.Header.Set("user-agent", fmt.Sprintf("EP%s(youme-proxy: server Linux 6)(0)", appVersion))
	req.Header.Set("content-type", "application/x-www-form-urlencoded")

	apiResp, err := c.doRequest(req)
	if err != nil {
		return fmt.Errorf("login request: %w", err)
	}
	if apiResp.Code != codeSuccess {
		return fmt.Errorf("login failed: code=%d msg=%s", apiResp.Code, apiResp.Msg)
	}

	var login LoginData
	if err := json.Unmarshal(apiResp.Data, &login); err != nil {
		return fmt.Errorf("parsing login data: %w", err)
	}

	c.mu.Lock()
	c.token = login.Token
	c.userID = login.ID
	c.mu.Unlock()

	c.logger.Info("logged in to Eazable", "user_id", login.ID, "username", login.UserName)
	return nil
}

// EnsureAuth logs in if no token is cached.
func (c *Client) EnsureAuth() error {
	c.mu.RLock()
	hasToken := c.token != ""
	c.mu.RUnlock()
	if hasToken {
		return nil
	}
	return c.Login()
}

// authenticatedGet performs a GET with auth headers, auto re-logging in on -200.
func (c *Client) authenticatedGet(path string) (*APIResponse, error) {
	if err := c.EnsureAuth(); err != nil {
		return nil, err
	}

	req, err := http.NewRequest("GET", c.cfg.BaseURL+path, nil)
	if err != nil {
		return nil, err
	}
	c.setAuthHeaders(req)

	apiResp, err := c.doRequest(req)
	if err != nil {
		return nil, err
	}

	if apiResp.Code == codeTokenExpired {
		c.logger.Info("token expired, re-logging in")
		c.mu.Lock()
		c.token = ""
		c.mu.Unlock()
		if err := c.Login(); err != nil {
			return nil, fmt.Errorf("re-login failed: %w", err)
		}
		// Retry once.
		req, err = http.NewRequest("GET", c.cfg.BaseURL+path, nil)
		if err != nil {
			return nil, err
		}
		c.setAuthHeaders(req)
		return c.doRequest(req)
	}

	return apiResp, nil
}

// authenticatedPost performs a POST with auth headers, auto re-logging in on -200.
func (c *Client) authenticatedPost(path string) (*APIResponse, error) {
	if err := c.EnsureAuth(); err != nil {
		return nil, err
	}

	req, err := http.NewRequest("POST", c.cfg.BaseURL+path, nil)
	if err != nil {
		return nil, err
	}
	c.setAuthHeaders(req)

	apiResp, err := c.doRequest(req)
	if err != nil {
		return nil, err
	}

	if apiResp.Code == codeTokenExpired {
		c.logger.Info("token expired, re-logging in")
		c.mu.Lock()
		c.token = ""
		c.mu.Unlock()
		if err := c.Login(); err != nil {
			return nil, fmt.Errorf("re-login failed: %w", err)
		}
		req, err = http.NewRequest("POST", c.cfg.BaseURL+path, nil)
		if err != nil {
			return nil, err
		}
		c.setAuthHeaders(req)
		return c.doRequest(req)
	}

	return apiResp, nil
}

// GetDoors returns the list of doors the user has access to.
func (c *Client) GetDoors() ([]Door, error) {
	apiResp, err := c.authenticatedGet("/v1/api/users/property/doors")
	if err != nil {
		return nil, err
	}
	if apiResp.Code != codeSuccess {
		return nil, fmt.Errorf("get doors failed: code=%d msg=%s", apiResp.Code, apiResp.Msg)
	}

	var doors []Door
	if err := json.Unmarshal(apiResp.Data, &doors); err != nil {
		return nil, fmt.Errorf("parsing doors: %w", err)
	}

	// Refresh the door-name cache so unlock logging can resolve names.
	cache := make(map[int]string, len(doors))
	for _, d := range doors {
		cache[d.DoorID] = d.DisplayName
	}
	c.mu.Lock()
	c.doors = cache
	c.mu.Unlock()

	return doors, nil
}

// DoorName returns the cached display name for a door ID, or "" if unknown.
// The cache is populated by GetDoors; no live fetch is performed here.
func (c *Client) DoorName(doorID int) string {
	c.mu.RLock()
	defer c.mu.RUnlock()
	return c.doors[doorID]
}

// UnlockDoor sends an unlock command for the given door ID.
func (c *Client) UnlockDoor(doorID int) error {
	path := fmt.Sprintf("/v1/api/users/property/doors/%d/openRecord", doorID)
	apiResp, err := c.authenticatedPost(path)
	if err != nil {
		return err
	}
	if apiResp.Code != codeSuccess {
		return fmt.Errorf("unlock failed: code=%d msg=%s", apiResp.Code, apiResp.Msg)
	}
	return nil
}

// GetMaintenanceStatus checks the system maintenance status.
func (c *Client) GetMaintenanceStatus() (*APIResponse, error) {
	req, err := http.NewRequest("GET", c.cfg.BaseURL+"/v1/api/users/open/maintenance", nil)
	if err != nil {
		return nil, fmt.Errorf("creating request: %w", err)
	}
	
	// Use standard headers but do not force auth/login.
	c.setAuthHeaders(req)

	return c.doRequest(req)
}
