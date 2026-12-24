package main

import (
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
	"syscall"
	"unsafe"
)

const (
	createNoWindow = 0x08000000
	stdInputHandle = ^uintptr(9)  // STD_INPUT_HANDLE = -10 (two's complement: ^9)
	stdOutHandle   = ^uintptr(10) // STD_OUTPUT_HANDLE = -11
)

var (
	kernel32       = syscall.NewLazyDLL("kernel32.dll")
	procGetStdH    = kernel32.NewProc("GetStdHandle")
	procGetConsMod = kernel32.NewProc("GetConsoleMode")
)

func fileExists(p string) bool {
	info, err := os.Stat(p)
	return err == nil && !info.IsDir()
}

func isWindowsAppsStub(p string) bool {
	return strings.Contains(strings.ToLower(filepath.Clean(p)), `\microsoft\windowsapps\`)
}

func hasConsole(stdHandle uintptr) bool {
	h, _, _ := procGetStdH.Call(stdHandle)
	if h == 0 || h == ^uintptr(0) {
		return false
	}
	var mode uint32
	r, _, _ := procGetConsMod.Call(h, uintptr(unsafe.Pointer(&mode)))
	return r != 0
}

func wantsTTY(args []string) bool {
	for i := 0; i < len(args); i++ {
		low := strings.ToLower(args[i])
		if (low == "--backend" || low == "-backend") && i+1 < len(args) {
			if strings.EqualFold(args[i+1], "tty") {
				return true
			}
		}
		if strings.HasPrefix(low, "--backend=") || strings.HasPrefix(low, "-backend=") {
			if strings.EqualFold(strings.SplitN(low, "=", 2)[1], "tty") {
				return true
			}
		}
	}
	return false
}

func findPython() (string, []string, error) {
	if envPy := strings.TrimSpace(os.Getenv("VIA54_ASKPASS_PYTHON")); envPy != "" {
		if fileExists(envPy) {
			return envPy, nil, nil
		}
	}

	candidates := []string{
		`C:\Users\via54Lab\AppData\Local\Programs\Python\Python313\python.exe`,
	}
	if localApp := os.Getenv("LOCALAPPDATA"); localApp != "" {
		pyRoot := filepath.Join(localApp, "Programs", "Python")
		if entries, err := os.ReadDir(pyRoot); err == nil {
			var dirs []string
			for _, e := range entries {
				if e.IsDir() && strings.HasPrefix(strings.ToLower(e.Name()), "python3") {
					dirs = append(dirs, e.Name())
				}
			}
			sort.Sort(sort.Reverse(sort.StringSlice(dirs)))
			for _, d := range dirs {
				candidates = append(candidates, filepath.Join(pyRoot, d, "python.exe"))
			}
		}
	}
	for _, c := range candidates {
		if fileExists(c) && !isWindowsAppsStub(c) {
			return c, nil, nil
		}
	}

	for _, name := range []string{"python.exe", "python3.exe"} {
		if p, err := exec.LookPath(name); err == nil && !isWindowsAppsStub(p) {
			return p, nil, nil
		}
	}

	if pyLauncher, err := exec.LookPath("py.exe"); err == nil && !isWindowsAppsStub(pyLauncher) {
		return pyLauncher, []string{"-3"}, nil
	}

	return "", nil, errors.New("no usable Python 3 interpreter found (WindowsApps stub skipped)")
}

func findScript() (string, error) {
	if envScript := strings.TrimSpace(os.Getenv("VIA54_ASKPASS_SCRIPT")); envScript != "" {
		if fileExists(envScript) {
			return envScript, nil
		}
	}

	exePath, _ := os.Executable()
	exeDir := filepath.Dir(exePath)

	candidates := []string{
		`D:\agent\ai\projects\via54Askpass\askpass.py`,
		filepath.Join(exeDir, "askpass.py"),
		filepath.Join(exeDir, "via54askpass.pyz"),
	}
	for _, c := range candidates {
		if fileExists(c) {
			return c, nil
		}
	}
	return "", errors.New("via54Askpass script (askpass.py / via54askpass.pyz) not found")
}

func main() {
	pyExe, pyPrefix, err := findPython()
	if err != nil {
		fmt.Fprintf(os.Stderr, "via54askpass: %v\n", err)
		os.Exit(3)
	}
	scriptPath, err := findScript()
	if err != nil {
		fmt.Fprintf(os.Stderr, "via54askpass: %v\n", err)
		os.Exit(3)
	}

	argv := make([]string, 0, len(pyPrefix)+1+len(os.Args)-1)
	argv = append(argv, pyPrefix...)
	argv = append(argv, scriptPath)
	argv = append(argv, os.Args[1:]...)

	cmd := exec.Command(pyExe, argv...)
	cmd.Stdin = os.Stdin
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr

	// Preserve caller argv0 across shims and enforce UTF-8 stdio without BOM/CRLF surprises.
	env := os.Environ()
	filtered := make([]string, 0, len(env)+3)
	for _, kv := range env {
		up := strings.ToUpper(kv)
		if strings.HasPrefix(up, "PYTHONUTF8=") ||
			strings.HasPrefix(up, "PYTHONIOENCODING=") ||
			strings.HasPrefix(up, "VIA54_ASKPASS_ARGV0=") {
			continue
		}
		filtered = append(filtered, kv)
	}
	filtered = append(filtered,
		"PYTHONUTF8=1",
		"PYTHONIOENCODING=utf-8",
		"VIA54_ASKPASS_ARGV0="+os.Args[0],
	)
	cmd.Env = filtered

	// Avoid flashing a console window when spawned headless by OpenSSH/Git/GUI agents.
	if !wantsTTY(os.Args[1:]) && !hasConsole(stdOutHandle) && !hasConsole(stdInputHandle) {
		cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: createNoWindow}
	}

	if err := cmd.Run(); err != nil {
		var exitErr *exec.ExitError
		if errors.As(err, &exitErr) {
			os.Exit(exitErr.ExitCode())
		}
		fmt.Fprintf(os.Stderr, "via54askpass: failed to launch python: %v\n", err)
		os.Exit(3)
	}
}
