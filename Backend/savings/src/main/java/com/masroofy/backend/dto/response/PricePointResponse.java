package com.masroofy.backend.dto.response;

import java.time.LocalDate;

/** One day's price in a chart (GET /api/history). */
public record PricePointResponse(LocalDate date, double price) { }
