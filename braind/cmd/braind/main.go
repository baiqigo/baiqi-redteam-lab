package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"os/signal"
	"path/filepath"
	"syscall"
	"time"

	"opentgtylab/braind/internal/api"
	"opentgtylab/braind/internal/cases"
	"opentgtylab/braind/internal/runtime"
)

const version = "0.2.0"

func main() {
	if len(os.Args) < 2 {
		printUsage()
		os.Exit(2)
	}
	switch os.Args[1] {
	case "version":
		fmt.Println(version)
	case "serve":
		if err := cmdServe(os.Args[2:]); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
	case "doctor":
		if err := cmdDoctor(os.Args[2:]); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
	case "case":
		if err := cmdCase(os.Args[2:]); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
	case "help", "-h", "--help":
		printUsage()
	default:
		fmt.Fprintf(os.Stderr, "unknown command: %s\n", os.Args[1])
		printUsage()
		os.Exit(2)
	}
}

func printUsage() {
	fmt.Fprintf(os.Stderr, `braind — OpenTgtyLab Brain control plane (Go)

Usage:
  braind serve --root <repo> --addr :8765
  braind doctor --root <repo>
  braind case create --root <repo> --url <target> [--name <id>] [--objective <text>]
  braind case list --root <repo>
  braind case show --root <repo> <case-id>
  braind case run --root <repo> <case-id> [--adapter orchestrator|synthetic]
  braind case events --root <repo> <case-id> [--after N]
  braind version

Env:
  OPEN_TGTYLAB_ROOT   default repo root
  BRAIN_ACCESS_TOKEN  optional Bearer token
  BRAIN_CORS_ORIGINS  comma-separated origins
`)
}

func flagValue(args []string, name, fallback string) string {
	for i := 0; i < len(args); i++ {
		if args[i] == name && i+1 < len(args) {
			return args[i+1]
		}
		if len(args[i]) > len(name)+1 && args[i][:len(name)+1] == name+"=" {
			return args[i][len(name)+1:]
		}
	}
	return fallback
}

func flagHas(args []string, name string) bool {
	for _, a := range args {
		if a == name {
			return true
		}
	}
	return false
}

func resolveRoot(args []string) (string, error) {
	root := flagValue(args, "--root", os.Getenv("OPEN_TGTYLAB_ROOT"))
	if root == "" {
		cwd, err := os.Getwd()
		if err != nil {
			return "", err
		}
		if filepath.Base(cwd) == "braind" {
			root = filepath.Dir(cwd)
		} else if _, err := os.Stat(filepath.Join(cwd, "braind")); err == nil {
			root = cwd
		} else {
			root = cwd
		}
	}
	return filepath.Abs(root)
}

func cmdServe(args []string) error {
	root, err := resolveRoot(args)
	if err != nil {
		return err
	}
	addr := flagValue(args, "--addr", ":8765")
	srv, err := api.NewServer(root)
	if err != nil {
		return err
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	fmt.Printf("braind listening on %s root=%s\n", addr, root)
	return srv.ListenAndServe(ctx, addr)
}

func cmdDoctor(args []string) error {
	root, err := resolveRoot(args)
	if err != nil {
		return err
	}
	repo, err := cases.NewRepository(root)
	if err != nil {
		return err
	}
	sup := runtime.NewSupervisor(repo)
	fmt.Println("OpenTgtyLab Brain capability report (go)")
	fmt.Printf("  repository: %s\n", root)
	fmt.Printf("  braind: %s\n", version)
	for _, c := range sup.Capabilities() {
		fmt.Printf("  %-24s %-12s %s\n", c.ID, c.Status, c.Detail)
	}
	cfgPath := filepath.Join(root, "config", "brain-runtime.json")
	if raw, err := os.ReadFile(cfgPath); err == nil {
		var cfg map[string]any
		if json.Unmarshal(raw, &cfg) == nil {
			engine, _ := cfg["engine"].(string)
			if engine == "" {
				engine = "go"
			}
			fmt.Printf("  engine: %s\n", engine)
			if gb, ok := cfg["go_binary"].(string); ok {
				fmt.Printf("  go_binary: %s\n", gb)
			}
		}
	}
	return nil
}

func cmdCase(args []string) error {
	if len(args) < 1 {
		return fmt.Errorf("case subcommand required: create|list|show|run|events")
	}
	root, err := resolveRoot(args)
	if err != nil {
		return err
	}
	repo, err := cases.NewRepository(root)
	if err != nil {
		return err
	}
	switch args[0] {
	case "create":
		url := flagValue(args, "--url", "")
		if url == "" {
			return fmt.Errorf("--url is required")
		}
		name := flagValue(args, "--name", "")
		var namePtr *string
		if name != "" {
			namePtr = &name
		}
		objText := flagValue(args, "--objective", "")
		var objective map[string]any
		if objText != "" {
			objective = map[string]any{"text": objText}
		}
		snap, err := repo.Create(cases.CreateInput{
			TargetURL:  url,
			Name:       namePtr,
			Objective:  objective,
			PolicyMode: flagValue(args, "--policy", "guided"),
			Lane:       flagValue(args, "--lane", "web"),
		})
		if err != nil {
			return err
		}
		return printJSON(snap)
	case "list":
		return printJSON(map[string]any{"cases": repo.ListCases()})
	case "show":
		id := positional(args, 1)
		if id == "" {
			return fmt.Errorf("case id required")
		}
		sum, err := repo.Summarize(id)
		if err != nil {
			return err
		}
		return printJSON(sum)
	case "run":
		id := positional(args, 1)
		if id == "" {
			return fmt.Errorf("case id required")
		}
		if _, err := repo.EnsureOpen(id); err != nil {
			return err
		}
		adapter := flagValue(args, "--adapter", "orchestrator")
		sup := runtime.NewSupervisor(repo)
		run, err := sup.Start(context.Background(), id, adapter, fmt.Sprintf("cli-%d", time.Now().UnixNano()))
		if err != nil {
			return err
		}
		// poll until terminal for local UX
		deadline := time.Now().Add(60 * time.Second)
		for time.Now().Before(deadline) {
			for _, item := range sup.ListRuns(id) {
				if item["run_id"] == run.RunID {
					status, _ := item["status"].(string)
					if status == "succeeded" || status == "failed" || status == "cancelled" || status == "unavailable" {
						return printJSON(item)
					}
				}
			}
			time.Sleep(200 * time.Millisecond)
		}
		return printJSON(run.ToMap())
	case "events":
		id := positional(args, 1)
		if id == "" {
			return fmt.Errorf("case id required")
		}
		after := 0
		if v := flagValue(args, "--after", "0"); v != "" {
			fmt.Sscanf(v, "%d", &after)
		}
		events, err := repo.EventsAfter(id, after)
		if err != nil {
			return err
		}
		return printJSON(map[string]any{"events": events})
	default:
		return fmt.Errorf("unknown case subcommand: %s", args[0])
	}
}

func positional(args []string, idx int) string {
	// skip flags
	pos := []string{}
	for i := 0; i < len(args); i++ {
		a := args[i]
		if a == "--root" || a == "--url" || a == "--name" || a == "--objective" || a == "--policy" || a == "--lane" || a == "--adapter" || a == "--after" {
			i++
			continue
		}
		if len(a) > 2 && a[:2] == "--" {
			continue
		}
		pos = append(pos, a)
	}
	// pos[0] is subcommand
	if len(pos) > idx {
		return pos[idx]
	}
	return ""
}

func printJSON(v any) error {
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	enc.SetEscapeHTML(false)
	return enc.Encode(v)
}
