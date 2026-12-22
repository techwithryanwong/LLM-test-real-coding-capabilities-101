// Package config loads notes service configuration from the environment.
package config

import (
	"fmt"
	"os"
	"strconv"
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

// LoadFrom reads configuration using the supplied lookup function.
func LoadFrom(get func(string) string) (Config, error) {
	cfg := Config{
		Addr:        valueOr(get("ADDR"), defaultAddr),
		DataFile:    valueOr(get("NOTES_FILE"), defaultDataFile),
		RetryBaseMS: defaultRetryBaseMS,
	}
	if raw := get("RETRY_BASE_MS"); raw != "" {
		ms, err := strconv.Atoi(raw)
		if err != nil || ms <= 0 {
			return Config{}, fmt.Errorf("invalid RETRY_BASE_MS %q: must be a positive integer", raw)
		}
		cfg.RetryBaseMS = ms
	}
	return cfg, nil
}

func valueOr(v, fallback string) string {
	if v == "" {
		return fallback
	}
	return v
}
