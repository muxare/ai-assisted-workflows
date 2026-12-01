package main

import (
	"fmt"
	"net/http"

	"example.com/shop/internal/domain"
)

func main() { fmt.Println(http.StatusOK, domain.Order{}) }
