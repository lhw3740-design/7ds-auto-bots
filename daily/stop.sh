#!/bin/bash
# 일일 봇 멈추기: 다음 동작 전에 멈춘다(전투 중이면 전투는 게임이 계속 진행).
cd "$(dirname "$0")" && touch stop && echo "stop 파일 만듦 — 곧 멈춤"
