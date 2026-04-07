# Bynry Backend Engineering Intern - Case Study

Candidate: Mahendra Singh  
Role: Backend Engineering Intern  

## Overview
This repository contains my responses to the three parts of the Bynry Backend Engineering Intern case study:

1. Code Review & Debugging
2. Database Design
3. API Implementation

My approach focused on:
- correctness of business rules
- data integrity
- production safety
- scalability and maintainability

## Repository Contents
- `part1_code_review.md` - Issues, impact analysis, and corrected implementation for Part 1
- `part2_database_design.md` - Database design, schema reasoning, missing requirements, and design decisions for Part 2
- `part3_api_implementation.md` - Low-stock alerts API implementation, assumptions, edge cases, and approach for Part 3
- `schema.sql` - PostgreSQL-style schema DDL for the proposed design
- `app.py` - Sample Flask implementation for the low-stock alerts endpoint
- `requirements.txt` - Python dependencies for the sample implementation
- `backend_related_experience.txt` - Short text for the form field
- `form_fill_guide.txt` - Quick guide for filling the Google Form

## Assumptions
Because the prompt intentionally leaves some requirements incomplete, I documented assumptions in each section. Major assumptions include:
- SKU is unique across the platform
- Products are warehouse-independent; inventory is tracked per warehouse
- Price is stored as decimal
- Recent sales activity means at least one sale in the last 30 days
- Product type controls low-stock threshold

## How to Run the Sample API
```bash
git clone <your-repo-url>
cd bynry-backend-case-study
python -m venv venv
source venv/bin/activate   # On Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```


## Submission Links
- GitHub Repository: https://github.com/Mahendra0115/bynry-backend-case-study
- Google Doc Response:  https://docs.google.com/document/d/1WpOJDKpgW_BZXgpNvwP6rQBsvQzdWkr6ahNO8MFa8Zs/edit?usp=sharing

## Notes
- This repository is structured to make the reasoning easy to review during the live discussion.
- The focus is clarity, correctness, and production-oriented thinking rather than building a full enterprise application in the case-study time window.
