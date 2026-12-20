Feature: Inline Sleep Score Entry on Dashboard

  Scenario: Require a sleep score before completing "Add Sleep Score" and log it to Done
    Given the task file contains an active focused task "* 12/16 Add Sleep Score #focus"
    When I load the dashboard page
    Then the "Add Sleep Score" task row should display an inline input with placeholder "add sleep score"
    And the "Done" button for "Add Sleep Score" should be disabled
    When I enter "86" into the inline input for "Add Sleep Score"
    Then the "Done" button for "Add Sleep Score" should be enabled
    When I press "Enter" inside the inline input for "Add Sleep Score"
    Then the task file "# Done" section should contain "Add Sleep Score" with subtask "86"

  Scenario: Update subtask placeholder dynamically when typing "Add Sleep Score" in the task modal
    Given the task file contains an active focused task "* 12/16 Placeholder task #focus"
    When I load the dashboard page
    And I open the add task modal
    And I type "Add Sleep Score" into the task description field
    Then the subtask input placeholder in the add task modal should be "add sleep score"
  
  Scenario: Hide inline input for "Add Sleep Score" until the task is selected
    Given the task file contains an active task "* 12/20 Add Sleep Score"
    When I load the dashboard page
    Then the inline input for "Add Sleep Score" should be hidden
    When I select the "Add Sleep Score" task row
    Then the "Add Sleep Score" task row should display an inline input with placeholder "add sleep score"