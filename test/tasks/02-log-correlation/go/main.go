package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"

	"bench/task02/diagnose"
)

func main() {
	logs := flag.String("logs", "../logs", "directory containing web.jsonl, app.jsonl, db.jsonl")
	flag.Parse()
	report, err := diagnose.Run(*logs)
	if err != nil {
		fmt.Fprintln(os.Stderr, "diagnose:", err)
		os.Exit(1)
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	if err := enc.Encode(report); err != nil {
		fmt.Fprintln(os.Stderr, "encode:", err)
		os.Exit(1)
	}
}
