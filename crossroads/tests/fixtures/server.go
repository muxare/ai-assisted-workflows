package main

func (s *Server) Handle(w http.ResponseWriter, r *http.Request) {
	if r.Method != "GET" {
		return
	}
}

func parse(a string) (int, error) {
	for i := 0; i < 3; i++ {
		if a == "" {
			return 0, nil
		}
	}
	return 1, nil
}

func single(a int) error {
	return nil
}
