// Package config loads notes service configuration from the environment.
package config

import (
	"fmt"
	"os"
	"strconv"
	"strings"
)

// Config holds runtime settings for the notes service.
type Config struct {
	Addr        string
	DataFile    string
	RetryBaseMS int
}

const (
	defaultAddr        = ":8080"
	defaultDataFile    = "./data/notes.json"
	defaultRetryBaseMS = 200
)

// Load reads configuration from the process environment.
func Load() (Config, error) {
	return LoadFrom(os.Getenv)
}

// LoadFrom reads configuration using the supplied lookup function. Documented
// NOTES_* names take precedence; legacy names are accepted as fallbacks.
func LoadFrom(get func(string) string) (Config, error) {
	cfg := Config{
		Addr:     stringSetting(get, "NOTES_ADDR", "ADDR", defaultAddr),
		DataFile: stringSetting(get, "NOTES_DATA_FILE", "NOTES_FILE", defaultDataFile),
	}
	raw := stringSetting(get, "NOTES_RETRY_BASE_MS", "RETRY_BASE_MS", strconv.Itoa(defaultRetryBaseMS))
	ms, err := parsePositiveInt(raw)
	if err != nil {
		return Config{}, fmt.Errorf("invalid retry base %q: must be a positive integer", raw)
	}
	cfg.RetryBaseMS = ms
	return cfg, nil
}

func nonEmptyTrimmed(v string) string {
	return strings.TrimSpace(v)
}

func stringSetting(get func(string) string, primary, legacy, fallback string) string {
	if v := nonEmptyTrimmed(get(primary)); v != "" {
		return v
	}
	if v := nonEmptyTrimmed(get(legacy)); v != "" {
		return v
	}
	return fallback
}

func parsePositiveInt(raw string) (int, error) {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return 0, fmt.Errorf("empty")
	}
	for _, r := range raw {
		if r < '0' || r > '9' {
			return 0, fmt.Errorf("not digits")
		}
	}
	n, err := strconv.Atoi(raw)
	if err != nil || n <= 0 {
		return 0, fmt.Errorf("not positive")
	}
	return n, nil
}
