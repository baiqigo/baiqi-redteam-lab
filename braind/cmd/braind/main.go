package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"os/signal"
	"path/filepath"
	"syscall"

	"opentgtylab/braind/internal/api"
	"opentgtylab/braind/internal/cases"
	"opentgtylab/braind/internal/runtime"
)

const version = "0.1.0"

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
  braind serve --root <repo> --addr :8080
  braind doctor --root <repo>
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

func resolveRoot(args []string) (string, error) {
	root := flagValue(args, "--root", os.Getenv("OPEN_TGTYLAB_ROOT"))
	if root == "" {
		// default: parent of braind module when running from source tree
		cwd, err := os.Getwd()
		if err != nil {
			return "", err
		}
		// if cwd is braind/, use parent; else cwd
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
	addr := flagValue(args, "--addr", ":8080")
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
		fmt.Printf("  %-16s %-12s %s\n", c.ID, c.Status, c.Detail)
	}
	// engine flag from config
	cfgPath := filepath.Join(root, "config", "brain-runtime.json")
	if raw, err := os.ReadFile(cfgPath); err == nil {
		var cfg map[string]any
		if json.Unmarshal(raw, &cfg) == nil {
			engine, _ := cfg["engine"].(string)
			if engine == "" {
				engine = "python"
			}
			fmt.Printf("  engine: %s\n", engine)
			if gb, ok := cfg["go_binary"].(string); ok {
				fmt.Printf("  go_binary: %s\n", gb)
			}
		}
	}
	return nil
}
