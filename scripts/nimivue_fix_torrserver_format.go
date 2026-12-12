// Correct only the reported fmt.Errorf diagnostic in the pinned TorrServer revision.
package main

import (
	"bytes"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"os"
	"strconv"
	"strings"
)

func patchSource(src []byte, line int) ([]byte, string, string, error) {
	fset := token.NewFileSet()
	file, err := parser.ParseFile(fset, "link.go", src, parser.AllErrors)
	if err != nil {
		return nil, "", "", err
	}
	hasFmt := false
	for _, imp := range file.Imports {
		if imp.Path.Value == "\"fmt\"" && (imp.Name == nil || imp.Name.Name == "fmt") {
			hasFmt = true
		}
	}
	if !hasFmt {
		return nil, "", "", fmt.Errorf("expected standard fmt import")
	}
	type candidate struct {
		start, end int
		old, next string
	}
	var hits []candidate
	ast.Inspect(file, func(n ast.Node) bool {
		call, ok := n.(*ast.CallExpr)
		if !ok || len(call.Args) < 2 || call.Ellipsis.IsValid() {
			return true
		}
		sel, ok := call.Fun.(*ast.SelectorExpr)
		if !ok || sel.Sel.Name != "Errorf" {
			return true
		}
		pkg, ok := sel.X.(*ast.Ident)
		if !ok || pkg.Name != "fmt" {
			return true
		}
		lit, ok := call.Args[0].(*ast.BasicLit)
		if !ok || lit.Kind != token.STRING {
			return true
		}
		if fset.Position(call.Pos()).Line != line && fset.Position(lit.Pos()).Line != line {
			return true
		}
		message, err := strconv.Unquote(lit.Value)
		if err != nil || strings.Contains(strings.ReplaceAll(message, "%%", ""), "%") {
			return true
		}
		// Preserve original message and arguments; use %v, not new error wrapping.
		next := message + ": %v" + strings.Repeat(", %v", len(call.Args)-2)
		hits = append(hits, candidate{
			fset.Position(lit.Pos()).Offset, fset.Position(lit.End()).Offset,
			lit.Value, strconv.Quote(next),
		})
		return true
	})
	if len(hits) != 1 {
		return nil, "", "", fmt.Errorf("expected exactly one matching literal fmt.Errorf at line %d; got %d", line, len(hits))
	}
	hit := hits[0]
	var out bytes.Buffer
	out.Write(src[:hit.start])
	out.WriteString(hit.next)
	out.Write(src[hit.end:])
	patched := out.Bytes()
	if _, err := parser.ParseFile(token.NewFileSet(), "link.go", patched, parser.AllErrors); err != nil {
		return nil, "", "", err
	}
	return patched, hit.old, hit.next, nil
}

func selfTest() error {
	src := []byte("package sample\nimport \"fmt\"\nfunc f(err error) error { return fmt.Errorf(\"link failed\", err) }\nfunc g(err error) error { return fmt.Errorf(\"other: %v\", err) }\n")
	want := strings.Replace(string(src), "\"link failed\"", "\"link failed: %v\"", 1)
	result, _, _, err := patchSource(src, 3)
	if err != nil || string(result) != want {
		return fmt.Errorf("single call test failed: %v", err)
	}
	for _, line := range []int{2, 4} {
		if _, _, _, err := patchSource(src, line); err == nil {
			return fmt.Errorf("unexpected edit at line %d", line)
		}
	}
	multiple := []byte("package sample\nimport \"fmt\"\nfunc f(a, b error) error { return fmt.Errorf(\"link failed\", a, b) }\n")
	result, _, _, err = patchSource(multiple, 3)
	if err != nil || !strings.Contains(string(result), "\"link failed: %v, %v\", a, b") {
		return fmt.Errorf("multiple argument test failed: %v", err)
	}
	ambiguous := []byte("package sample\nimport \"fmt\"\nfunc f(a error) { _ = fmt.Errorf(\"first\", a); _ = fmt.Errorf(\"second\", a) }\n")
	if _, _, _, err := patchSource(ambiguous, 3); err == nil {
		return fmt.Errorf("ambiguous source must be rejected")
	}
	escaped := []byte("package sample\nimport \"fmt\"\nfunc f(a error) error { return fmt.Errorf(\"100%% failed\", a) }\n")
	result, _, _, err = patchSource(escaped, 3)
	if err != nil || !strings.Contains(string(result), "\"100%% failed: %v\", a") {
		return fmt.Errorf("escaped percent test failed: %v", err)
	}
	fmt.Println("TorrServer diagnostic patch: 6 fixture checks passed")
	return nil
}

func run(args []string) error {
	if len(args) == 1 && args[0] == "--self-test" {
		return selfTest()
	}
	if len(args) != 3 || args[0] != "--" {
		return fmt.Errorf("usage: go run helper.go -- SOURCE LINE")
	}
	line, err := strconv.Atoi(args[2])
	if err != nil || line < 1 {
		return fmt.Errorf("invalid diagnostic line")
	}
	path := args[1]
	info, err := os.Stat(path)
	if err != nil {
		return err
	}
	if !info.Mode().IsRegular() {
		return fmt.Errorf("expected a regular source file")
	}
	src, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	patched, before, after, err := patchSource(src, line)
	if err != nil {
		return err
	}
	if err := os.WriteFile(path, patched, info.Mode().Perm()); err != nil {
		return err
	}
	fmt.Printf("Corrected pinned fmt.Errorf at line %d\nBefore: %s\nAfter:  %s\n", line, before, after)
	return nil
}

func main() {
	if err := run(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
