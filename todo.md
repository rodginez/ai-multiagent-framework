
17/04/26
# Initial setup guided by a config agent
Now, how do I test it? It should work like this:

* I run the script
* It asks me questions about the project name, problem I want to solve, the agents I need
* When it has all the info, it creates the new project in a new folder named after the project
* After it is done, it helps the user to configure it to run locally from Claude Chat


# Create new agents after initial setup
I want an agent that creates new agents after everything is configured 

# Refactor agents
I could reach the conclusion that the division of work between agents is not good and I want to refactor them, redistributing the responsabilities. 

# Suggest new agents based on usage
Other functionality is an agent that examines the previous conversations and detects and suggests if creating new agents is advisable (need to think about the usage part, how the agent will have context to suggest without being too expensive to run)