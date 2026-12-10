$(function () {
    
     
    function evaluateForm(){
        let val = $('#selected_deck').val();

        if(!val && $('.error-text').hasClass('hidden'))
            $('.error-text').removeClass('hidden');
        else if(val && !$('.error-text').hasClass('hidden'))
            $('.error-text').addClass('hidden');
    
    }

    function updateCard(e) {
        let selectedValue = $('#deck-select').val();
        if(!selectedValue || selectedValue < 1)
            return;

        let deckData = $(`#deck-select option[value="${selectedValue}"]`).data();

        lastModified = deckData.lastModified;
        var lastModifiedDateTime = new Date(0); 
        lastModifiedDateTime.setUTCSeconds(lastModified);

        // Deck names are user-controlled (and .data() decodes the template's escaping), so build the
        // preview with .text()/.attr() instead of interpolating into an HTML string.
        const card = $('<div class="col-md-4 mt-3">').append(
            $('<div class="card">').append(
                $('<div class="card-body">').append(
                    $('<img class="card-img">').attr('src', deckData.frontCard),
                    $('<h5 class="card-title">').text(deckData.name),
                    $('<div class="mb-2">').append(
                        '<strong>Last Update:</strong>',
                        $('<span>').text(` ${lastModifiedDateTime.toLocaleDateString()}`)
                    ),
                    $('<a target="_blank" class="btn btn-sm btn-info">View Decklist</a>').attr('href', deckData.url)
                )
            )
        );

        $('#deck_preview').empty();
        $('#deck_preview').append(card);
        $('#selected_deck').val(selectedValue);

        evaluateForm();
    };
    
    $('#deck-select').on('change', updateCard);
    $('#register-btn').on('click', evaluateForm);
});